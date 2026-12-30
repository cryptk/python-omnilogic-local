"""Tests for validating real-world fixture data from GitHub issues.

This test suite uses JSON fixture files from tests/fixtures/ directory, which contain
actual MSPConfig and Telemetry XML data from real OmniLogic hardware. Each fixture
represents a specific configuration reported in GitHub issues.

The tests validate:
- MSPConfig: System IDs, equipment names, counts, and types
- Telemetry: System IDs, state values, and telemetry counts
"""

from __future__ import annotations

import json
import pathlib
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, Mock, patch
from xml.etree import ElementTree as ET

import pytest

from pyomnilogic_local.api.api import OmniLogicAPI
from pyomnilogic_local.api.constants import XML_NAMESPACE
from pyomnilogic_local.api.exceptions import OmniConnectionError, OmniTimeoutError, OmniValidationError
from pyomnilogic_local.collections import EquipmentDict
from pyomnilogic_local.heater import Heater
from pyomnilogic_local.models.mspconfig import MSPConfig, MSPVirtualHeater
from pyomnilogic_local.models.telemetry import Telemetry, TelemetryHeater, TelemetryVirtualHeater
from pyomnilogic_local.omnilogic import OmniLogic, OmniLogicConfig
from pyomnilogic_local.omnitypes import BackyardState, HeaterMode, HeaterState, HeaterWhyOn, MessageType, OmniType
from pyomnilogic_local.util import OmniEquipmentNotInitializedError, OmniEquipmentNotReadyError

if TYPE_CHECKING:
    from pyomnilogic_local._base import OmniEquipment

# Path to fixtures directory
FIXTURES_DIR = pathlib.Path(__file__).parent / "fixtures"


def load_fixture(filename: str) -> dict[str, str]:
    """Load a fixture file and return the mspconfig and telemetry XML strings.

    Args:
        filename: Name of the fixture file (e.g., "issue-60.json")

    Returns:
        Dictionary with 'mspconfig' and 'telemetry' keys containing XML strings
    """
    fixture_path = FIXTURES_DIR / filename
    with fixture_path.open(encoding="utf-8") as f:
        return json.load(f)  # type: ignore[no-any-return]


def get_equipment_by_type(msp: MSPConfig, omni_type: OmniType) -> list[Any]:
    """Get all equipment of a specific type from MSPConfig.

    Args:
        msp: Parsed MSPConfig
        omni_type: Type of equipment to find

    Returns:
        List of equipment matching the type
    """
    equipment: list[OmniEquipment[Any, Any]] = []
    # Check backyard-level equipment
    for attr_name in ("relay", "sensor", "colorlogic_light"):
        if items := getattr(msp.backyard, attr_name, None):
            equipment.extend(item for item in items if item.omni_type == omni_type)

    # Check BoW-level equipment
    if msp.backyard.bow:
        for bow in msp.backyard.bow:
            for attr_name in ("filter", "heater", "pump", "relay", "sensor", "colorlogic_light", "chlorinator"):
                if items := getattr(bow, attr_name, None):
                    # Handle single items or lists
                    items_list = items if isinstance(items, list) else [items]
                    for item in items_list:
                        if item.omni_type == omni_type:
                            equipment.append(item)
                        # Check child equipment (e.g., heater equipment within virtual heater)
                        if hasattr(item, "heater_equipment") and item.heater_equipment:
                            equipment.extend(child for child in item.heater_equipment if child.omni_type == omni_type)
    return equipment


def make_heater_equipment_data(system_id: int, name: str, *, supports_cooling: bool) -> dict[str, Any]:
    """Create MSP config data for physical heater equipment."""
    return {
        "System-Id": system_id,
        "Name": name,
        "Type": "PET_HEATER",
        "Heater-Type": "HTR_HEAT_PUMP",
        "Enabled": True,
        "Min-Speed-For-Operation": 45,
        "Sensor-System-Id": 99,
        "SupportsCooling": supports_cooling,
    }


def make_heater(heater_equipment_data: list[dict[str, Any]] | None = None) -> Heater:
    """Create a virtual heater with configurable physical equipment."""
    if heater_equipment_data is None:
        heater_equipment_data = [
            make_heater_equipment_data(21, "Heat Pump", supports_cooling=True),
            make_heater_equipment_data(22, "Gas Heater", supports_cooling=False),
        ]
    heater_config = MSPVirtualHeater.model_validate(
        {
            "System-Id": 20,
            "Name": "Virtual Heater",
            "Enabled": True,
            "Current-Set-Point": 80,
            "Max-Settable-Water-Temp": 104,
            "Min-Settable-Water-Temp": 65,
            "Operation": [{OmniType.HEATER_EQUIP: equipment_data} for equipment_data in heater_equipment_data],
        },
    )
    heater_config.propagate_bow_id(7)

    virtual_telemetry = TelemetryVirtualHeater.model_validate(
        {
            "@systemId": 20,
            "@Current-Set-Point": 80,
            "@enable": True,
            "@SolarSetPoint": 0,
            "@Mode": HeaterMode.HEATING,
            "@SilentMode": 0,
            "@whyHeaterIsOn": HeaterWhyOn.STOP_HEATER,
        },
    )
    physical_telemetry = {
        equipment_data["System-Id"]: TelemetryHeater.model_validate(
            {
                "@systemId": equipment_data["System-Id"],
                "@heaterState": HeaterState.OFF,
                "@temp": 78,
                "@enable": True,
                "@priority": priority,
                "@maintainFor": 24,
            },
        )
        for priority, equipment_data in enumerate(heater_equipment_data, start=1)
    }

    def get_telem(system_id: int) -> TelemetryVirtualHeater | TelemetryHeater | None:
        if system_id == 20:
            return virtual_telemetry
        return physical_telemetry.get(system_id)

    telemetry = Mock(spec=Telemetry)
    telemetry.get_telem_by_systemid = Mock(side_effect=get_telem)

    omni = Mock()
    omni._api = Mock()
    omni._make_equipment_dict = Mock(side_effect=lambda items=None: EquipmentDict(items))
    omni._telemetry_dirty = False
    omni.backyard = SimpleNamespace(telemetry=SimpleNamespace(state=BackyardState.ON))

    return Heater(omni, heater_config, telemetry)


class TestHeaterControls:
    """Tests for Heater behavior using fixture-style equipment data."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("mode", "wire_value"),
        [
            (HeaterMode.HEATING, "0"),
            (HeaterMode.COOLING, "1"),
            (HeaterMode.AUTO, "2"),
            (HeaterMode.OFF, "3"),
        ],
        ids=["heating", "cooling", "auto", "off"],
    )
    async def test_heater_set_mode_generates_command_and_marks_telemetry_dirty(self, mode: HeaterMode, wire_value: str) -> None:
        """Send each supported mode through the real API and request a telemetry refresh."""
        heater = make_heater()
        api = OmniLogicAPI("controller.invalid")
        heater._omni._api = api
        assert heater._omni._telemetry_dirty is False

        with patch.object(api, "async_send", new_callable=AsyncMock) as mock_send:
            await heater.set_mode(mode)

            mock_send.assert_awaited_once()
            message_type, xml_payload = mock_send.call_args.args

        assert message_type is MessageType.SET_HEATER_MODE
        root = ET.fromstring(xml_payload)
        assert root.tag == f"{{{XML_NAMESPACE}}}Request"
        assert root.findtext(f"{{{XML_NAMESPACE}}}Name") == "SetUIHeaterModeCmd"
        parameters = root.findall(f"{{{XML_NAMESPACE}}}Parameters/{{{XML_NAMESPACE}}}Parameter")
        assert {parameter.attrib["name"]: parameter.text for parameter in parameters} == {
            "poolId": "7",
            "HeaterID": "20",
            "Mode": wire_value,
        }
        assert heater._omni._telemetry_dirty is True

    def test_heater_supports_cooling_when_any_heater_equipment_supports_cooling(self) -> None:
        """Test a virtual heater supports cooling when any physical heater equipment supports it."""
        heater = make_heater()

        assert len(heater.heater_equipment) == 2
        assert heater.heater_equipment["Heat Pump"].supports_cooling is True
        assert heater.heater_equipment["Gas Heater"].supports_cooling is False
        assert heater.supports_cooling is True

    def test_heater_cooling_equipment(self) -> None:
        """Test cooling_equipment returns only physical heater equipment that supports cooling."""
        heater = make_heater()

        cooling_equipment = heater.cooling_heater_equipment

        assert len(cooling_equipment) == 1
        assert cooling_equipment[0].name == "Heat Pump"


class TestHeaterModeGuards:
    """Tests for rejected and failed heater mode commands."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("initially_dirty", [False, True], ids=["clean", "dirty"])
    @pytest.mark.parametrize(
        "mode",
        [pytest.param(HeaterMode(99), id="unknown-mode"), pytest.param(1.9, id="fractional-number")],
    )
    async def test_set_mode_rejects_invalid_mode(self, mode: Any, initially_dirty: bool) -> None:
        """Reject invalid modes through the real API without changing the dirty flag."""
        heater = make_heater()
        api = OmniLogicAPI("controller.invalid")
        heater._omni._api = api
        heater._omni._telemetry_dirty = initially_dirty

        with (
            patch.object(api, "async_send", new_callable=AsyncMock) as mock_send,
            pytest.raises(OmniValidationError, match="mode must be a declared HeaterMode member"),
        ):
            await heater.set_mode(mode)

        mock_send.assert_not_called()
        assert heater._omni._telemetry_dirty is initially_dirty

    @pytest.mark.asyncio
    @pytest.mark.parametrize("initially_dirty", [False, True], ids=["clean", "dirty"])
    @pytest.mark.parametrize(
        "state",
        [BackyardState.SERVICE_MODE, BackyardState.CONFIG_MODE, BackyardState.TIMED_SERVICE_MODE],
        ids=["service", "configuration", "timed-service"],
    )
    async def test_set_mode_rejects_unready_backyard(self, state: BackyardState, initially_dirty: bool) -> None:
        """Reject mode changes without calling the API or changing the dirty flag."""
        heater = make_heater()
        heater._omni.backyard.telemetry.state = state
        heater._omni._telemetry_dirty = initially_dirty

        with (
            patch.object(heater._api, "async_set_heater_mode", new_callable=AsyncMock) as set_mode,
            pytest.raises(OmniEquipmentNotReadyError, match="Cannot set mode: equipment is not ready"),
        ):
            await heater.set_mode(HeaterMode.COOLING)

        set_mode.assert_not_called()
        assert heater._omni._telemetry_dirty is initially_dirty

    @pytest.mark.asyncio
    @pytest.mark.parametrize("initially_dirty", [False, True], ids=["clean", "dirty"])
    @pytest.mark.parametrize(
        ("bow_id", "system_id"),
        [(None, 20), (7, None), (None, None)],
        ids=["missing-bow-id", "missing-heater-id", "missing-both-ids"],
    )
    async def test_set_mode_rejects_missing_identifiers(
        self, monkeypatch: pytest.MonkeyPatch, bow_id: int | None, system_id: int | None, initially_dirty: bool
    ) -> None:
        """Reject missing identifiers before calling the API and preserve the dirty flag."""
        heater = make_heater()
        monkeypatch.setattr(heater.mspconfig, "bow_id", bow_id)
        monkeypatch.setattr(heater.mspconfig, "system_id", system_id)
        heater._omni._telemetry_dirty = initially_dirty

        with (
            patch.object(heater._api, "async_set_heater_mode", new_callable=AsyncMock) as set_mode,
            pytest.raises(OmniEquipmentNotInitializedError, match="Cannot set heater mode: bow_id or system_id is None"),
        ):
            await heater.set_mode(HeaterMode.COOLING)

        set_mode.assert_not_called()
        assert heater._omni._telemetry_dirty is initially_dirty

    @pytest.mark.asyncio
    @pytest.mark.parametrize("initially_dirty", [False, True], ids=["clean", "dirty"])
    @pytest.mark.parametrize("error_type", [OmniConnectionError, OmniTimeoutError], ids=["connection-error", "timeout"])
    async def test_set_mode_propagates_api_failure(self, error_type: type[Exception], initially_dirty: bool) -> None:
        """Propagate API failures through the real mode command and preserve the dirty flag."""
        heater = make_heater()
        api = OmniLogicAPI("controller.invalid")
        heater._omni._api = api
        heater._omni._telemetry_dirty = initially_dirty
        error = error_type("Heater mode command failed")

        with (
            patch.object(api, "async_send", new_callable=AsyncMock, side_effect=error) as mock_send,
            pytest.raises(error_type) as exc_info,
        ):
            await heater.set_mode(HeaterMode.COOLING)

        mock_send.assert_awaited_once()
        assert exc_info.value is error
        assert heater._omni._telemetry_dirty is initially_dirty


@pytest.mark.parametrize("method_name", ["set_temperature", "set_solar_temperature"], ids=["heater", "solar"])
class TestHeaterTemperatureControls:
    """Tests for normal and solar setpoints using equipment-specific limits."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("min_temp", "max_temp", "temperature"),
        [
            pytest.param(65, 104, 65, id="minimum"),
            pytest.param(65, 104, 80, id="within-range"),
            pytest.param(65, 104, 104, id="maximum"),
            pytest.param(70, 90, 70, id="custom-minimum"),
            pytest.param(70, 90, 80, id="within-custom-range"),
            pytest.param(70, 90, 90, id="custom-maximum"),
        ],
    )
    async def test_temperature_generates_command(self, method_name: str, min_temp: int, max_temp: int, temperature: int) -> None:
        """Send valid Fahrenheit setpoints through the real API, including both boundaries."""
        heater = make_heater()
        heater.mspconfig.min_temp = min_temp
        heater.mspconfig.max_temp = max_temp
        api = OmniLogicAPI("controller.invalid")
        heater._omni._api = api
        assert heater._omni._telemetry_dirty is False

        with patch.object(api, "async_send", new_callable=AsyncMock) as mock_send:
            await getattr(heater, method_name)(temperature)

            mock_send.assert_awaited_once()
            message_type, xml_payload = mock_send.call_args.args

        expected_message_type, expected_command = {
            "set_temperature": (MessageType.SET_HEATER, "SetUIHeaterCmd"),
            "set_solar_temperature": (MessageType.SET_SOLAR_SETPOINT, "SetUISolarSetPointCmd"),
        }[method_name]
        assert message_type is expected_message_type
        root = ET.fromstring(xml_payload)
        assert root.tag == f"{{{XML_NAMESPACE}}}Request"
        assert root.findtext(f"{{{XML_NAMESPACE}}}Name") == expected_command
        parameters = root.findall(f"{{{XML_NAMESPACE}}}Parameters/{{{XML_NAMESPACE}}}Parameter")
        assert {parameter.attrib["name"]: parameter.text for parameter in parameters} == {
            "poolId": "7",
            "HeaterID": "20",
            "Temp": str(temperature),
        }
        temp_parameter = root.find(f"{{{XML_NAMESPACE}}}Parameters/{{{XML_NAMESPACE}}}Parameter[@name='Temp']")
        assert temp_parameter is not None
        assert temp_parameter.get("unit") == "F"
        assert temp_parameter.get("dataType") == "int"
        assert heater._omni._telemetry_dirty is True

    @pytest.mark.asyncio
    @pytest.mark.parametrize("initially_dirty", [False, True], ids=["clean", "dirty"])
    @pytest.mark.parametrize(
        ("min_temp", "max_temp", "temperature"),
        [
            pytest.param(65, 104, 64, id="below-minimum"),
            pytest.param(65, 104, 105, id="above-maximum"),
            pytest.param(70, 90, 69, id="below-custom-minimum"),
            pytest.param(70, 90, 91, id="above-custom-maximum"),
        ],
    )
    async def test_temperature_rejects_out_of_range(
        self, method_name: str, min_temp: int, max_temp: int, temperature: int, initially_dirty: bool
    ) -> None:
        """Reject out-of-range setpoints without sending or changing the dirty flag."""
        heater = make_heater()
        heater.mspconfig.min_temp = min_temp
        heater.mspconfig.max_temp = max_temp
        api = OmniLogicAPI("controller.invalid")
        heater._omni._api = api
        heater._omni._telemetry_dirty = initially_dirty

        with (
            patch.object(api, "async_send", new_callable=AsyncMock) as mock_send,
            pytest.raises(ValueError, match="outside valid range"),
        ):
            await getattr(heater, method_name)(temperature)

        mock_send.assert_not_called()
        assert heater._omni._telemetry_dirty is initially_dirty

    @pytest.mark.asyncio
    @pytest.mark.parametrize("initially_dirty", [False, True], ids=["clean", "dirty"])
    @pytest.mark.parametrize(
        ("bow_id", "system_id"),
        [(None, 20), (7, None), (None, None)],
        ids=["missing-bow-id", "missing-heater-id", "missing-both-ids"],
    )
    async def test_temperature_rejects_missing_identifiers(
        self, monkeypatch: pytest.MonkeyPatch, method_name: str, bow_id: int | None, system_id: int | None, initially_dirty: bool
    ) -> None:
        """Reject missing identifiers without sending or changing the dirty flag."""
        heater = make_heater()
        monkeypatch.setattr(heater.mspconfig, "bow_id", bow_id)
        monkeypatch.setattr(heater.mspconfig, "system_id", system_id)
        api = OmniLogicAPI("controller.invalid")
        heater._omni._api = api
        heater._omni._telemetry_dirty = initially_dirty

        with (
            patch.object(api, "async_send", new_callable=AsyncMock) as mock_send,
            pytest.raises(OmniEquipmentNotInitializedError, match="bow_id or system_id is None"),
        ):
            await getattr(heater, method_name)(80)

        mock_send.assert_not_called()
        assert heater._omni._telemetry_dirty is initially_dirty


class TestHeaterCooling:
    """Tests for cooling capability discovery and configuration refreshes."""

    @pytest.mark.parametrize(
        ("capability_fields", "expected_cooling_ids"),
        [
            pytest.param([{"SupportsCooling": False}, {"SupportsCooling": False}], (), id="heat-only"),
            pytest.param([{}], (), id="missing-flag"),
            pytest.param([{"SupportsCooling": None}], (), id="null-flag"),
            pytest.param([], (), id="no-equipment"),
            pytest.param(
                [{"SupportsCooling": True}, {"SupportsCooling": True}, {"SupportsCooling": False}, {}],
                (21, 22),
                id="multiple-cooling-units",
            ),
            pytest.param([{}, {"SupportsCooling": False}, {"SupportsCooling": True}], (23,), id="cooling-unit-last"),
        ],
    )
    def test_cooling_capabilities(
        self, capability_fields: list[dict[str, bool | None]], expected_cooling_ids: tuple[int, ...]
    ) -> None:
        """Report only explicitly cooling-capable units from parsed configuration."""
        equipment_data = []
        for system_id, fields in enumerate(capability_fields, start=21):
            data = make_heater_equipment_data(system_id, f"Heater {system_id}", supports_cooling=False)
            del data["SupportsCooling"]
            data.update(fields)
            equipment_data.append(data)
        heater = make_heater(equipment_data)

        assert len(heater.heater_equipment) == len(capability_fields)
        for equipment, fields in zip(heater.heater_equipment, capability_fields, strict=True):
            assert equipment.supports_cooling is fields.get("SupportsCooling")
        assert heater.supports_cooling is bool(expected_cooling_ids)
        cooling_equipment = heater.cooling_heater_equipment
        assert isinstance(cooling_equipment, tuple)
        assert tuple(equipment.system_id for equipment in cooling_equipment) == expected_cooling_ids
        for equipment in cooling_equipment:
            assert equipment is heater.heater_equipment[equipment.system_id]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("initial_cooling", "refreshed_cooling"),
        [
            pytest.param(False, True, id="gains-cooling"),
            pytest.param(True, False, id="loses-cooling"),
            pytest.param(True, None, id="capability-becomes-unknown"),
            pytest.param(None, True, id="unknown-gains-cooling"),
        ],
    )
    async def test_cooling_capabilities_after_refresh(self, initial_cooling: bool | None, refreshed_cooling: bool | None) -> None:
        """Expose changed cooling capabilities after a public controller refresh."""
        fixture_data = load_fixture("issue-144.json")
        initial_config = MSPConfig.load_xml(fixture_data["mspconfig"])
        assert initial_config.backyard.bow is not None
        initial_heater = initial_config.backyard.bow[0].heater
        assert initial_heater is not None
        assert initial_heater.heater_equipment is not None
        initial_heater.heater_equipment[0].supports_cooling = initial_cooling

        refreshed_config = initial_config.model_copy(deep=True)
        assert refreshed_config.backyard.bow is not None
        refreshed_heater = refreshed_config.backyard.bow[0].heater
        assert refreshed_heater is not None
        assert refreshed_heater.heater_equipment is not None
        refreshed_heater.heater_equipment[0].supports_cooling = refreshed_cooling

        omni = OmniLogic(OmniLogicConfig(host="controller.invalid"))
        with (
            patch.object(omni._api, "async_get_telemetry", new_callable=AsyncMock) as get_telemetry,
            patch.object(omni._api, "async_get_mspconfig", new_callable=AsyncMock) as get_mspconfig,
        ):
            get_telemetry.return_value = Telemetry.load_xml(fixture_data["telemetry"])
            get_mspconfig.side_effect = [initial_config, refreshed_config]

            await omni.refresh(force_telemetry=True, force_mspconfig=True)
            heater = omni.backyard.bow[3].heater
            assert heater is not None
            assert heater.supports_cooling is (initial_cooling is True)
            assert tuple(equipment.system_id for equipment in heater.cooling_heater_equipment) == (
                (16,) if initial_cooling is True else ()
            )

            await omni.refresh(force_telemetry=True, force_mspconfig=True)
            heater = omni.backyard.bow[3].heater
            assert heater is not None
            assert heater.heater_equipment[16].supports_cooling is refreshed_cooling
            assert heater.supports_cooling is (refreshed_cooling is True)
            assert tuple(equipment.system_id for equipment in heater.cooling_heater_equipment) == (
                (16,) if refreshed_cooling is True else ()
            )


class TestIssue144:
    """Tests for issue-144.json fixture.

    System configuration:
    - 1 Body of Water (Pool)
    - ColorLogic UCL light
    - Heat pump
    - Filter pump
    """

    @pytest.fixture
    def fixture_data(self) -> dict[str, str]:
        """Load issue-144 fixture data."""
        return load_fixture("issue-144.json")

    def test_mspconfig(self, fixture_data: dict[str, str], subtests: pytest.Subtests) -> None:
        """Test MSPConfig parsing for issue-144."""
        msp = MSPConfig.load_xml(fixture_data["mspconfig"])

        with subtests.test(msg="backyard exists"):
            assert msp.backyard is not None
            assert msp.backyard.name == "Backyard"

        with subtests.test(msg="body of water count"):
            assert msp.backyard.bow is not None
            assert len(msp.backyard.bow) == 1

        with subtests.test(msg="pool configuration"):
            assert msp.backyard.bow is not None
            pool = msp.backyard.bow[0]
            assert pool.system_id == 3
            assert pool.name == "Pool"
            assert pool.omni_type == OmniType.BOW

        with subtests.test(msg="filter configuration"):
            filters = get_equipment_by_type(msp, OmniType.FILTER)
            assert len(filters) == 1
            assert filters[0].system_id == 4
            assert filters[0].name == "Filter Pump"

        with subtests.test(msg="heater equipment configuration"):
            heaters = get_equipment_by_type(msp, OmniType.HEATER_EQUIP)
            assert len(heaters) == 1
            assert heaters[0].system_id == 16
            assert heaters[0].name == "Heat Pump"

        with subtests.test(msg="colorlogic light configuration"):
            lights = get_equipment_by_type(msp, OmniType.CL_LIGHT)
            assert len(lights) == 1
            assert lights[0].system_id == 9
            assert lights[0].name == "UCL"

    def test_telemetry(self, fixture_data: dict[str, str], subtests: pytest.Subtests) -> None:
        """Test Telemetry parsing for issue-144."""
        telem = Telemetry.load_xml(fixture_data["telemetry"])

        with subtests.test(msg="backyard telemetry"):
            assert telem.backyard is not None
            assert telem.backyard.system_id == 0
            assert telem.backyard.air_temp == 66

        with subtests.test(msg="body of water telemetry"):
            assert len(telem.bow) == 1
            pool = telem.bow[0]
            assert pool.system_id == 3
            assert pool.water_temp == -1  # No valid reading

        with subtests.test(msg="filter telemetry"):
            assert telem.filter is not None
            assert len(telem.filter) == 1
            filter_telem = telem.filter[0]
            assert filter_telem.system_id == 4

        with subtests.test(msg="virtual heater telemetry"):
            assert telem.virtual_heater is not None
            assert len(telem.virtual_heater) == 1
            vh = telem.virtual_heater[0]
            assert vh.system_id == 15
            assert vh.current_set_point == 65

        with subtests.test(msg="heater equipment telemetry"):
            assert telem.heater is not None
            assert len(telem.heater) == 1
            heater = telem.heater[0]
            assert heater.system_id == 16

        with subtests.test(msg="colorlogic light telemetry"):
            assert telem.colorlogic_light is not None
            assert len(telem.colorlogic_light) == 1
            light = telem.colorlogic_light[0]
            assert light.system_id == 9


class TestIssue163:
    """Tests for issue-163.json fixture.

    System configuration:
    - 1 Body of Water (Pool)
    - Salt chlorinator
    - Variable speed pump
    - Fountain pump
    """

    @pytest.fixture
    def fixture_data(self) -> dict[str, str]:
        """Load issue-163 fixture data."""
        return load_fixture("issue-163.json")

    def test_mspconfig(self, fixture_data: dict[str, str], subtests: pytest.Subtests) -> None:
        """Test MSPConfig parsing for issue-163."""
        msp = MSPConfig.load_xml(fixture_data["mspconfig"])

        with subtests.test(msg="backyard exists"):
            assert msp.backyard is not None
            assert msp.backyard.name == "Backyard"

        with subtests.test(msg="body of water count"):
            assert msp.backyard.bow is not None
            assert len(msp.backyard.bow) == 1

        with subtests.test(msg="pool configuration"):
            assert msp.backyard.bow is not None
            pool = msp.backyard.bow[0]
            assert pool.system_id == 10
            assert pool.name == "Pool"
            assert pool.omni_type == OmniType.BOW

        with subtests.test(msg="filter configuration"):
            filters = get_equipment_by_type(msp, OmniType.FILTER)
            assert len(filters) == 1
            assert filters[0].system_id == 11
            assert filters[0].name == "Filter Pump"

        with subtests.test(msg="chlorinator configuration"):
            chlorinators = get_equipment_by_type(msp, OmniType.CHLORINATOR)
            assert len(chlorinators) == 1
            assert chlorinators[0].system_id == 12
            assert chlorinators[0].name == "Chlorinator"

        with subtests.test(msg="pump configuration"):
            pumps = get_equipment_by_type(msp, OmniType.PUMP)
            assert len(pumps) == 1
            assert pumps[0].system_id == 14
            assert pumps[0].name == "Fountain"

        with subtests.test(msg="backyard sensors"):
            assert msp.backyard.sensor is not None
            assert len(msp.backyard.sensor) == 1
            assert msp.backyard.sensor[0].system_id == 16

    def test_telemetry(self, fixture_data: dict[str, str], subtests: pytest.Subtests) -> None:
        """Test Telemetry parsing for issue-163."""
        telem = Telemetry.load_xml(fixture_data["telemetry"])

        with subtests.test(msg="backyard telemetry"):
            assert telem.backyard is not None
            assert telem.backyard.system_id == 0
            assert telem.backyard.air_temp == 110

        with subtests.test(msg="body of water telemetry"):
            assert len(telem.bow) == 1
            pool = telem.bow[0]
            assert pool.system_id == 10
            assert pool.water_temp == 84

        with subtests.test(msg="filter telemetry"):
            assert telem.filter is not None
            assert len(telem.filter) == 1
            filter_telem = telem.filter[0]
            assert filter_telem.system_id == 11
            assert filter_telem.speed == 60
            assert filter_telem.state.name == "ON"

        with subtests.test(msg="chlorinator telemetry"):
            assert telem.chlorinator is not None
            assert len(telem.chlorinator) == 1
            chlor = telem.chlorinator[0]
            assert chlor.system_id == 12
            assert chlor.status_raw == 68
            assert chlor.avg_salt_level == 2942

        with subtests.test(msg="pump telemetry"):
            assert telem.pump is not None
            assert len(telem.pump) == 1
            pump = telem.pump[0]
            assert pump.system_id == 14
            assert pump.speed == 0
            assert pump.state.name == "OFF"


class TestIssue60:
    """Tests for issue-60.json fixture.

    System configuration:
    - 2 Bodies of Water (Pool and Spa)
    - Multiple lights, relays, pumps, heaters
    - ColorLogic lights with V2 support
    - Solar and gas heaters
    """

    @pytest.fixture
    def fixture_data(self) -> dict[str, str]:
        """Load issue-60 fixture data."""
        return load_fixture("issue-60.json")

    def test_mspconfig(self, fixture_data: dict[str, str], subtests: pytest.Subtests) -> None:
        """Test MSPConfig parsing for issue-60."""
        msp = MSPConfig.load_xml(fixture_data["mspconfig"])

        with subtests.test(msg="backyard exists"):
            assert msp.backyard is not None
            assert msp.backyard.name == "Backyard"

        with subtests.test(msg="body of water count"):
            assert msp.backyard.bow is not None
            assert len(msp.backyard.bow) == 2

        with subtests.test(msg="pool configuration"):
            assert msp.backyard.bow is not None
            pool = msp.backyard.bow[0]
            assert pool.system_id == 1
            assert pool.name == "Pool"
            assert pool.omni_type == OmniType.BOW

        with subtests.test(msg="spa configuration"):
            assert msp.backyard.bow is not None
            spa = msp.backyard.bow[1]
            assert spa.system_id == 8
            assert spa.name == "Spa"

        with subtests.test(msg="colorlogic light count"):
            lights = get_equipment_by_type(msp, OmniType.CL_LIGHT)
            assert len(lights) == 3
            # Pool has 2 lights, Spa has 1
            light_ids = sorted([light.system_id for light in lights])
            assert light_ids == [13, 23, 24]

        with subtests.test(msg="relay count"):
            relays = get_equipment_by_type(msp, OmniType.RELAY)
            assert len(relays) >= 3
            relay_names = [relay.name for relay in relays]
            assert "Yard Lights" in relay_names
            assert "Blower" in relay_names

        with subtests.test(msg="pump count"):
            pumps = get_equipment_by_type(msp, OmniType.PUMP)
            assert len(pumps) == 1
            assert pumps[0].system_id == 14
            assert pumps[0].name == "Jet"

        with subtests.test(msg="filter count"):
            filters = get_equipment_by_type(msp, OmniType.FILTER)
            # Should have 2 filters (one per BoW)
            assert len(filters) == 2

        with subtests.test(msg="heater equipment"):
            heaters = get_equipment_by_type(msp, OmniType.HEATER_EQUIP)
            # Should have 4 heater equipment (2 gas + 2 solar)
            assert len(heaters) == 4
            heater_names = [h.name for h in heaters]
            assert heater_names.count("Gas") == 2
            assert heater_names.count("Solar") == 2

    def test_telemetry(self, fixture_data: dict[str, str], subtests: pytest.Subtests) -> None:
        """Test Telemetry parsing for issue-60."""
        telem = Telemetry.load_xml(fixture_data["telemetry"])

        with subtests.test(msg="backyard telemetry"):
            assert telem.backyard is not None
            assert telem.backyard.system_id == 0
            assert telem.backyard.air_temp == 67

        with subtests.test(msg="body of water telemetry count"):
            assert len(telem.bow) == 2
            bow_ids = sorted([bow.system_id for bow in telem.bow])
            assert bow_ids == [1, 8]

        with subtests.test(msg="pool water temp"):
            pool_bow = next(bow for bow in telem.bow if bow.system_id == 1)
            assert pool_bow.water_temp == 74

        with subtests.test(msg="spa water temp"):
            spa_bow = next(bow for bow in telem.bow if bow.system_id == 8)
            assert spa_bow.water_temp == -1  # No valid reading

        with subtests.test(msg="filter telemetry"):
            assert telem.filter is not None
            assert len(telem.filter) == 2
            # Pool filter running
            pool_filter = next(f for f in telem.filter if f.system_id == 3)
            assert pool_filter.speed == 31
            assert pool_filter.power == 79

        with subtests.test(msg="colorlogic light telemetry"):
            assert telem.colorlogic_light is not None
            assert len(telem.colorlogic_light) == 3
            light_ids = sorted([light.system_id for light in telem.colorlogic_light])
            assert light_ids == [13, 23, 24]

        with subtests.test(msg="relay telemetry"):
            assert telem.relay is not None
            assert len(telem.relay) == 3
            # Check yard lights relay is on
            yard_relay = next(r for r in telem.relay if r.system_id == 27)
            assert yard_relay.state.value == 1  # ON

        with subtests.test(msg="pump telemetry"):
            assert telem.pump is not None
            assert len(telem.pump) == 1
            assert telem.pump[0].system_id == 14
            assert telem.pump[0].state.value == 0  # OFF

        with subtests.test(msg="heater telemetry"):
            assert telem.heater is not None
            assert len(telem.heater) == 4
            heater_ids = sorted([h.system_id for h in telem.heater])
            assert heater_ids == [5, 12, 18, 19]

        with subtests.test(msg="group telemetry"):
            assert telem.group is not None
            assert len(telem.group) == 2
            group_ids = sorted([g.system_id for g in telem.group])
            assert group_ids == [33, 40]


# Add a parametrized test to quickly check all fixtures can be parsed
FIXTURE_FILES = sorted([f.name for f in FIXTURES_DIR.glob("issue-*.json")])


@pytest.mark.parametrize("fixture_file", FIXTURE_FILES)
def test_fixture_parses_without_error(fixture_file: str) -> None:
    """Verify that all fixture files can be parsed without errors.

    This is a smoke test to ensure basic parsing works for all fixtures.
    Detailed validation is done in fixture-specific test classes.

    Args:
        fixture_file: Name of the fixture file to test
    """
    data = load_fixture(fixture_file)

    # Parse MSPConfig
    if data.get("mspconfig"):
        msp = MSPConfig.load_xml(data["mspconfig"])
        assert msp is not None
        assert msp.backyard is not None

    # Parse Telemetry
    if data.get("telemetry"):
        telem = Telemetry.load_xml(data["telemetry"])
        assert telem is not None
        assert telem.backyard is not None
