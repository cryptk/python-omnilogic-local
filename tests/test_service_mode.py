"""Telemetry must still parse while the controller is in Service Mode.

In Service Mode the controller only reports the <Backyard> element, without any <BodyOfWater> (see #156).
"""

from __future__ import annotations

import json
import pathlib
import re
from unittest.mock import AsyncMock

import pytest

from pyomnilogic_local.models.mspconfig import MSPConfig
from pyomnilogic_local.models.telemetry import Telemetry
from pyomnilogic_local.omnilogic import OmniLogic, OmniLogicConfig
from pyomnilogic_local.omnitypes import BackyardState

FIXTURES = [
    pytest.param(json.loads(path.read_text(encoding="utf-8")), id=path.stem)
    for path in sorted((pathlib.Path(__file__).parent / "fixtures").glob("*.json"))
]


def service_mode(xml: str) -> str:
    """The telemetry reduced to its Backyard element, with the state set to Service Mode."""
    backyard = re.search(r"<Backyard [^>]*/>", xml)
    assert backyard is not None
    element, count = re.subn(r' state="\d+"', ' state="2"', backyard.group())
    assert count == 1
    return f'<?xml version="1.0" encoding="UTF-8" ?><STATUS version="1.11">{element}</STATUS>'


@pytest.mark.parametrize("fixture", FIXTURES)
def test_service_mode_telemetry_parses(fixture: dict[str, str]) -> None:
    """Telemetry without any BodyOfWater parses, with an empty bow list."""
    telemetry = Telemetry.load_xml(service_mode(fixture["telemetry"]))
    assert telemetry.backyard.state is BackyardState.SERVICE_MODE
    assert telemetry.bow == []


@pytest.mark.asyncio
@pytest.mark.parametrize("fixture", FIXTURES)
async def test_refresh_through_service_mode(fixture: dict[str, str]) -> None:
    """Equipment is not ready during Service Mode, and its telemetry returns afterwards."""
    normal = Telemetry.load_xml(fixture["telemetry"])
    locked_out = Telemetry.load_xml(service_mode(fixture["telemetry"]))

    omni = OmniLogic(OmniLogicConfig(host="127.0.0.1"))
    omni._api = AsyncMock()
    omni._api.async_get_mspconfig.return_value = MSPConfig.load_xml(fixture["mspconfig"])
    omni._api.async_get_telemetry.side_effect = [normal, locked_out, normal]

    await omni.refresh(force_telemetry=True)
    assert not omni.backyard.is_service_mode
    water_temps = [bow.water_temp for bow in omni.all_bows.values()]
    filters_ready = [filt.is_ready for filt in omni.all_filters.values()]
    assert water_temps
    assert any(filters_ready)

    await omni.refresh(force_telemetry=True)
    assert omni.backyard.is_service_mode
    assert len(omni.all_bows) == len(water_temps)
    assert not any(bow.is_ready for bow in omni.all_bows.values())
    assert not any(filt.is_ready for filt in omni.all_filters.values())

    await omni.refresh(force_telemetry=True)
    assert not omni.backyard.is_service_mode
    assert [bow.water_temp for bow in omni.all_bows.values()] == water_temps
    assert [filt.is_ready for filt in omni.all_filters.values()] == filters_ready
