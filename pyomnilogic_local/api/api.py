from __future__ import annotations

import asyncio
import logging
import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING, Literal, overload

from pyomnilogic_local.models.chlorinator_diagnostics import ChlorinatorMeasurement, ChlorinatorRelayPolarity
from pyomnilogic_local.models.filter_diagnostics import FilterDiagnostics
from pyomnilogic_local.models.mspconfig import MSPConfig
from pyomnilogic_local.models.telemetry import Telemetry
from pyomnilogic_local.omnitypes import ColorLogicBrightness, ColorLogicSpeed, HeaterMode, MessageType
from pyomnilogic_local.util import is_unknown_member

from .constants import (
    DEFAULT_CONTROLLER_PORT,
    DEFAULT_RESPONSE_TIMEOUT,
    MAX_SPEED_PERCENT,
    MAX_TEMPERATURE_F,
    MIN_SPEED_PERCENT,
    MIN_TEMPERATURE_F,
    XML_ENCODING,
    XML_NAMESPACE,
)
from .exceptions import OmniValidationError
from .protocol import OmniLogicProtocol

if TYPE_CHECKING:
    from pyomnilogic_local.omnitypes import LightShows

_LOGGER = logging.getLogger(__name__)


def _validate_temperature(temperature: int, param_name: str = "temperature") -> None:
    """Validate temperature is within acceptable range.

    Args:
        temperature: Temperature value in Fahrenheit.
        param_name: Name of the parameter for error messages.

    Raises:
        OmniValidationException: If temperature is out of range.
    """
    if not isinstance(temperature, int):
        msg = f"{param_name} must be an integer, got {type(temperature).__name__}"
        raise OmniValidationError(msg)
    if not MIN_TEMPERATURE_F <= temperature <= MAX_TEMPERATURE_F:
        msg = f"{param_name} must be between {MIN_TEMPERATURE_F}°F and {MAX_TEMPERATURE_F}°F, got {temperature}°F"
        raise OmniValidationError(msg)


def _validate_speed(speed: int, param_name: str = "speed") -> None:
    """Validate speed percentage is within acceptable range.

    Args:
        speed: Speed percentage (0-100).
        param_name: Name of the parameter for error messages.

    Raises:
        OmniValidationException: If speed is out of range.
    """
    if not isinstance(speed, int):
        msg = f"{param_name} must be an integer, got {type(speed).__name__}"
        raise OmniValidationError(msg)
    if not MIN_SPEED_PERCENT <= speed <= MAX_SPEED_PERCENT:
        msg = f"{param_name} must be between {MIN_SPEED_PERCENT} and {MAX_SPEED_PERCENT}, got {speed}"
        raise OmniValidationError(msg)


def _validate_id(id_value: int, param_name: str) -> None:
    """Validate an ID is a positive integer.

    Args:
        id_value: The ID value to validate.
        param_name: Name of the parameter for error messages.

    Raises:
        OmniValidationException: If ID is invalid.
    """
    if not isinstance(id_value, int):
        msg = f"{param_name} must be an integer, got {type(id_value).__name__}"
        raise OmniValidationError(msg)
    if id_value < 0:
        msg = f"{param_name} must be non-negative, got {id_value}"
        raise OmniValidationError(msg)


class OmniLogicAPI:
    def __init__(
        self, controller_ip: str, controller_port: int = DEFAULT_CONTROLLER_PORT, response_timeout: float = DEFAULT_RESPONSE_TIMEOUT
    ) -> None:
        """Initialize the OmniLogic API client.

        Args:
            controller_ip: IP address of the OmniLogic controller.
            controller_port: UDP port of the OmniLogic controller (default: 10444).
            response_timeout: Timeout in seconds for receiving responses (default: 5.0).

        Raises:
            OmniValidationException: If parameters are invalid.
        """
        if not controller_ip:
            msg = "controller_ip cannot be empty"
            raise OmniValidationError(msg)
        if not isinstance(controller_port, int) or controller_port <= 0 or controller_port > 65535:
            msg = f"controller_port must be between 1 and 65535, got {controller_port}"
            raise OmniValidationError(msg)
        if not isinstance(response_timeout, (int, float)) or response_timeout <= 0:
            msg = f"response_timeout must be positive, got {response_timeout}"
            raise OmniValidationError(msg)

        self.controller_ip = controller_ip
        self.controller_port = controller_port
        self.response_timeout = response_timeout

    async def async_send(self, message_type: MessageType, message: str) -> None:
        """Send a message via the Hayward Omni UDP protocol along with properly handling timeouts and responses.

        Args:
            message_type (MessageType): A selection from MessageType indicating what type of communication you are sending
            message (str): The XML body of the message to deliver

        Returns:
            None
        """
        loop = asyncio.get_running_loop()
        transport, protocol = await loop.create_datagram_endpoint(OmniLogicProtocol, remote_addr=(self.controller_ip, self.controller_port))

        try:
            await protocol.async_send(message_type, message)
        finally:
            transport.close()

    async def async_send_and_receive(self, message_type: MessageType, message: str) -> str:
        """Convenience method to send a message and receive a response without needing to specify need_response every time.

        Args:
            message_type (MessageType): A selection from MessageType indicating what type of communication you are sending
            message (str): The message payload to send.

        Returns:
            str: The response body sent from the Omni
        """
        loop = asyncio.get_running_loop()
        transport, protocol = await loop.create_datagram_endpoint(OmniLogicProtocol, remote_addr=(self.controller_ip, self.controller_port))

        try:
            resp = await protocol.async_send_and_receive(message_type, message)
        finally:
            transport.close()

        return resp

    @overload
    async def async_get_mspconfig(self, raw: Literal[True]) -> str: ...
    @overload
    async def async_get_mspconfig(self, raw: Literal[False]) -> MSPConfig: ...
    @overload
    async def async_get_mspconfig(self) -> MSPConfig: ...
    async def async_get_mspconfig(self, raw: bool = False) -> MSPConfig | str:
        """Retrieve the MSPConfig from the Omni, optionally parse it into a pydantic model.

        Args:
            raw (bool): Do not parse the response into a Pydantic model, just return the raw XML. Defaults to False.

        Returns:
            MSPConfig|str: Either a parsed .models.mspconfig.MSPConfig object or a str depending on arg raw
        """
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "RequestConfiguration"

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending RequestConfiguration with body: %s", req_body)

        resp = await self.async_send_and_receive(MessageType.REQUEST_CONFIGURATION, req_body)

        _LOGGER.debug("Received response for RequestConfiguration: %s", resp)

        if raw:
            return resp
        return MSPConfig.load_xml(resp)

    @overload
    async def async_get_filter_diagnostics(self, pool_id: int, equipment_id: int, raw: Literal[True]) -> str: ...
    @overload
    async def async_get_filter_diagnostics(self, pool_id: int, equipment_id: int, raw: Literal[False]) -> FilterDiagnostics: ...
    @overload
    async def async_get_filter_diagnostics(self, pool_id: int, equipment_id: int) -> FilterDiagnostics: ...
    @overload
    async def async_get_filter_diagnostics(self, pool_id: int, equipment_id: int, raw: bool) -> FilterDiagnostics | str: ...
    async def async_get_filter_diagnostics(self, pool_id: int, equipment_id: int, raw: bool = False) -> FilterDiagnostics | str:
        """Retrieve filter diagnostics from the Omni, optionally parse it into a pydantic model.

        Args:
            pool_id (int): The Pool/BodyOfWater ID that you want to address
            equipment_id (int): Which equipment_id within that Pool to address
            raw (bool): Do not parse the response into a Pydantic model, just return the raw XML. Defaults to False.

        Returns:
            FilterDiagnostics|str: Either a parsed .models.mspconfig.FilterDiagnostics object or a str depending on arg raw
        """
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "GetUIFilterDiagnosticInfo"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="equipmentId", dataType="int")
        parameter.text = str(equipment_id)

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending GetUIFilterDiagnosticInfo with body: %s", req_body)

        resp = await self.async_send_and_receive(MessageType.GET_FILTER_DIAGNOSTIC, req_body)

        _LOGGER.debug("Received response for GetUIFilterDiagnosticInfo: %s", resp)

        if raw:
            return resp
        return FilterDiagnostics.load_xml(resp)

    @overload
    async def async_get_chlorinator_measurement(self, pool_id: int, chlorinator_id: int, raw: Literal[True]) -> str: ...
    @overload
    async def async_get_chlorinator_measurement(self, pool_id: int, chlorinator_id: int, raw: Literal[False]) -> ChlorinatorMeasurement: ...
    @overload
    async def async_get_chlorinator_measurement(self, pool_id: int, chlorinator_id: int) -> ChlorinatorMeasurement: ...
    async def async_get_chlorinator_measurement(self, pool_id: int, chlorinator_id: int, raw: bool = False) -> ChlorinatorMeasurement | str:
        """Retrieve electrical, temperature, and salt measurements from a chlorinator.

        Args:
            pool_id: Body-of-water system ID.
            chlorinator_id: Physical chlorinator equipment ID.
            raw: Return the raw XML response instead of a parsed model.

        Returns:
            Parsed chlorinator measurements or the raw XML response.
        """
        req_body = self._build_chlorinator_diagnostic_request("GetCHLORMeasurement", pool_id, chlorinator_id)
        resp = await self.async_send_and_receive(MessageType.GET_FILTER_DIAGNOSTIC, req_body)
        if raw:
            return resp
        return ChlorinatorMeasurement.load_xml(resp)

    @overload
    async def async_get_chlorinator_relay_polarity(self, pool_id: int, chlorinator_id: int, raw: Literal[True]) -> str: ...
    @overload
    async def async_get_chlorinator_relay_polarity(
        self, pool_id: int, chlorinator_id: int, raw: Literal[False]
    ) -> ChlorinatorRelayPolarity: ...
    @overload
    async def async_get_chlorinator_relay_polarity(self, pool_id: int, chlorinator_id: int) -> ChlorinatorRelayPolarity: ...
    async def async_get_chlorinator_relay_polarity(
        self, pool_id: int, chlorinator_id: int, raw: bool = False
    ) -> ChlorinatorRelayPolarity | str:
        """Retrieve the relay polarity from physical chlorinator equipment.

        Args:
            pool_id: Body-of-water system ID.
            chlorinator_id: Physical chlorinator equipment ID.
            raw: Return the raw XML response instead of a parsed model.

        Returns:
            Parsed relay polarity or the raw XML response.
        """
        req_body = self._build_chlorinator_diagnostic_request("GetCHLORRelayPolarity", pool_id, chlorinator_id)
        resp = await self.async_send_and_receive(MessageType.GET_FILTER_DIAGNOSTIC, req_body)
        if raw:
            return resp
        return ChlorinatorRelayPolarity.load_xml(resp)

    @staticmethod
    def _build_chlorinator_diagnostic_request(operation: str, pool_id: int, chlorinator_id: int) -> str:
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})
        name_element = ET.SubElement(body_element, "Name")
        name_element.text = operation
        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="PoolID", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="ChlorID", dataType="int")
        parameter.text = str(chlorinator_id)
        return ET.tostring(body_element, xml_declaration=True, encoding="unicode")

    @overload
    async def async_get_telemetry(self, raw: Literal[True]) -> str: ...
    @overload
    async def async_get_telemetry(self, raw: Literal[False]) -> Telemetry: ...
    @overload
    async def async_get_telemetry(self) -> Telemetry: ...
    async def async_get_telemetry(self, raw: bool = False) -> Telemetry | str:
        """Retrieve the current telemetry data from the Omni, optionally parse it into a pydantic model.

        Returns:
            Telemetry|str: Either a parsed .models.telemetry.Telemetry object or a str depending on arg raw
        """
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "RequestTelemetryData"

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending RequestTelemetryData with body: %s", req_body)

        resp = await self.async_send_and_receive(MessageType.GET_TELEMETRY, req_body)

        _LOGGER.debug("Received response for RequestTelemetryData: %s", resp)

        if raw:
            return resp
        return Telemetry.load_xml(resp)

    async def async_set_heater(
        self,
        pool_id: int,
        equipment_id: int,
        temperature: int,
    ) -> None:
        """Set the temperature for a heater on the Omni.

        Args:
            pool_id (int): The Pool/BodyOfWater ID that you want to address
            equipment_id (int): Which equipment_id within that Pool to address
            temperature (int): What temperature to request (must be in Fahrenheit)

        Returns:
            None
        """
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetUIHeaterCmd"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="HeaterID", dataType="int", alias="EquipmentID")
        parameter.text = str(equipment_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Temp", dataType="int", unit="F", alias="Data")
        parameter.text = str(temperature)

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetUIHeaterCmd with body: %s", req_body)

        return await self.async_send(MessageType.SET_HEATER, req_body)

    async def async_set_solar_heater(
        self,
        pool_id: int,
        equipment_id: int,
        temperature: int,
    ) -> None:
        """Set the solar set point for a heater on the Omni.

        Args:
            pool_id (int): The Pool/BodyOfWater ID that you want to address
            equipment_id (int): Which equipment_id within that Pool to address
            temperature (int): What temperature to request (must be in Fahrenheit)

        Returns:
            None
        """
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetUISolarSetPointCmd"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="HeaterID", dataType="int", alias="EquipmentID")
        parameter.text = str(equipment_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Temp", dataType="int", unit="F", alias="Data")
        parameter.text = str(temperature)

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetUISolarSetPointCmd with body: %s", req_body)

        return await self.async_send(MessageType.SET_SOLAR_SETPOINT, req_body)

    async def async_set_heater_mode(
        self,
        pool_id: int,
        equipment_id: int,
        mode: HeaterMode,
    ) -> None:
        """Set what mode (Heat/Cool/Auto/Off) the heater should use.

        Args:
            pool_id (int): The Pool/BodyOfWater ID that you want to address
            equipment_id (int): Which equipment_id within that Pool to address
            mode (HeaterMode): What mode should the heater operate under

        Returns:
            None

        Raises:
            OmniValidationError: If mode is not a declared HeaterMode member.
        """
        if not isinstance(mode, HeaterMode) or is_unknown_member(mode):
            msg = "mode must be a declared HeaterMode member (HEATING, COOLING, AUTO, or OFF)"
            raise OmniValidationError(msg)

        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetUIHeaterModeCmd"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="HeaterID", dataType="int", alias="EquipmentID")
        parameter.text = str(equipment_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Mode", dataType="int", alias="Data")
        parameter.text = str(mode.value)

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetUIHeaterModeCmd with body: %s", req_body)

        return await self.async_send(MessageType.SET_HEATER_MODE, req_body)

    async def async_set_heater_enable(
        self,
        pool_id: int,
        equipment_id: int,
        enabled: int | bool,
    ) -> None:
        """Send a SetHeaterEnable XML API call to the Hayward Omni pool controller.

        Args:
            pool_id (int): The Pool/BodyOfWater ID that you want to address
            equipment_id (int): Which equipment_id within that Pool to address
            enabled (bool, optional): Turn the heater on (True) or off (False)

        Returns:
            _type_: _description_
        """
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetHeaterEnable"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="HeaterID", dataType="int", alias="EquipmentID")
        parameter.text = str(equipment_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Enabled", dataType="bool", alias="Data")
        parameter.text = str(int(enabled))

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetHeaterEnable with body: %s", req_body)

        return await self.async_send(MessageType.SET_HEATER_ENABLE, req_body)

    async def async_set_equipment(
        self,
        pool_id: int,
        equipment_id: int,
        is_on: int | bool | str,
        is_countdown_timer: bool = False,
        start_time_hours: int = 0,
        start_time_minutes: int = 0,
        end_time_hours: int = 0,
        end_time_minutes: int = 0,
        days_active: int = 0,
        recurring: bool = False,
    ) -> None:
        """Control a piece of equipment, turning it on/off or setting a value (E.g.: filter speed), optionally scheduling it.

        Args:
            pool_id (int): The Pool/BodyOfWater ID that you want to address
            equipment_id (int): Which equipment_id within that Pool to address
            is_on (Union[int,bool]): For most equipment items, True/False to turn on/off.
                For Variable Speed Pumps, you can optionally provide an int from 0-100 to set the speed percentage with 0 being Off.
                The interpretation of value depends on the piece of equipment being targeted.
            is_countdown_timer (bool, optional): For potential future use, included to be "API complete". Defaults to False.
            start_time_hours (int, optional): For potential future use, included to be "API complete". Defaults to 0.
            start_time_minutes (int, optional): For potential future use, included to be "API complete". Defaults to 0.
            end_time_hours (int, optional): For potential future use, included to be "API complete". Defaults to 0.
            end_time_minutes (int, optional): For potential future use, included to be "API complete". Defaults to 0.
            days_active (int, optional): For potential future use, included to be "API complete". Defaults to 0.
            recurring (bool, optional): For potential future use, included to be "API complete". Defaults to False.
        """
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetUIEquipmentCmd"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="equipmentId", dataType="int")
        parameter.text = str(equipment_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="isOn", dataType="int", alias="Data")
        parameter.text = str(int(is_on))
        parameter = ET.SubElement(parameters_element, "Parameter", name="IsCountDownTimer", dataType="bool")
        parameter.text = str(int(is_countdown_timer))
        parameter = ET.SubElement(parameters_element, "Parameter", name="StartTimeHours", dataType="int")
        parameter.text = str(start_time_hours)
        parameter = ET.SubElement(parameters_element, "Parameter", name="StartTimeMinutes", dataType="int")
        parameter.text = str(start_time_minutes)
        parameter = ET.SubElement(parameters_element, "Parameter", name="EndTimeHours", dataType="int")
        parameter.text = str(end_time_hours)
        parameter = ET.SubElement(parameters_element, "Parameter", name="EndTimeMinutes", dataType="int")
        parameter.text = str(end_time_minutes)
        parameter = ET.SubElement(parameters_element, "Parameter", name="DaysActive", dataType="int")
        parameter.text = str(days_active)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Recurring", dataType="bool")
        parameter.text = str(int(recurring))

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetUIEquipmentCmd with body: %s", req_body)

        return await self.async_send(MessageType.SET_EQUIPMENT, req_body)

    async def async_set_filter_speed(self, pool_id: int, equipment_id: int, speed: int) -> None:
        """Set the speed for a variable speed filter/pump.

        Args:
            pool_id (int): The Pool/BodyOfWater ID that you want to address
            equipment_id (int): Which equipment_id within that Pool to address
            speed (int): Speed value from 0-100 to set the filter to.  A value of 0 will turn the filter off.
        """
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetUIFilterSpeedCmd"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="FilterID", dataType="int", alias="equipment_id")
        parameter.text = str(equipment_id)
        # NOTE: Despite the API calling it RPM here, the speed value is a percentage from 1-100
        parameter = ET.SubElement(parameters_element, "Parameter", name="Speed", dataType="int", unit="RPM", alias="Data")
        parameter.text = str(speed)

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetUIFilterSpeedCmd with body: %s", req_body)

        return await self.async_send(MessageType.SET_FILTER_SPEED, req_body)

    async def async_set_light_show(
        self,
        pool_id: int,
        equipment_id: int,
        show: LightShows,
        speed: ColorLogicSpeed = ColorLogicSpeed.ONE_TIMES,
        brightness: ColorLogicBrightness = ColorLogicBrightness.ONE_HUNDRED_PERCENT,
        reserved: int = 0,
        is_countdown_timer: bool = False,
        start_time_hours: int = 0,
        start_time_minutes: int = 0,
        end_time_hours: int = 0,
        end_time_minutes: int = 0,
        days_active: int = 0,
        recurring: bool = False,
    ) -> None:
        """Set the desired light show/speed/brightness for a ColorLogic light.

        Args:
            pool_id (int): The Pool/BodyOfWater ID that you want to address
            equipment_id (int): Which equipment_id within that Pool to address
            show (ColorLogicShow): ColorLogicShow to set the light to
            speed (ColorLogicSpeed, optional): Speed to animate the show. Defaults to 4.  0-8 which map to:
            brightness (ColorLogicBrightness, optional): How bright should the light be. Defaults to 4. 0-4 which map to:
            reserved (int, optional): Reserved. Defaults to 0.
            is_countdown_timer (bool, optional): For potential future use, included to be "API complete". Defaults to False.
            start_time_hours (int, optional): For potential future use, included to be "API complete". Defaults to 0.
            start_time_minutes (int, optional): For potential future use, included to be "API complete". Defaults to 0.
            end_time_hours (int, optional): For potential future use, included to be "API complete". Defaults to 0.
            end_time_minutes (int, optional): For potential future use, included to be "API complete". Defaults to 0.
            days_active (int, optional): For potential future use, included to be "API complete". Defaults to 0.
            recurring (bool, optional): For potential future use, included to be "API complete". Defaults to False.
        """
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetStandAloneLightShow"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="LightID", dataType="int", alias="equipment_id")
        parameter.text = str(equipment_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Show", dataType="byte")
        parameter.text = str(show.value)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Speed", dataType="byte")
        parameter.text = str(speed.value)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Brightness", dataType="byte")
        parameter.text = str(brightness.value)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Reserved", dataType="byte")
        parameter.text = str(reserved)
        parameter = ET.SubElement(parameters_element, "Parameter", name="IsCountDownTimer", dataType="bool")
        parameter.text = str(int(is_countdown_timer))
        parameter = ET.SubElement(parameters_element, "Parameter", name="StartTimeHours", dataType="int")
        parameter.text = str(start_time_hours)
        parameter = ET.SubElement(parameters_element, "Parameter", name="StartTimeMinutes", dataType="int")
        parameter.text = str(start_time_minutes)
        parameter = ET.SubElement(parameters_element, "Parameter", name="EndTimeHours", dataType="int")
        parameter.text = str(end_time_hours)
        parameter = ET.SubElement(parameters_element, "Parameter", name="EndTimeMinutes", dataType="int")
        parameter.text = str(end_time_minutes)
        parameter = ET.SubElement(parameters_element, "Parameter", name="DaysActive", dataType="int")
        parameter.text = str(days_active)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Recurring", dataType="bool")
        parameter.text = str(int(recurring))

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetStandAloneLightShow with body: %s", req_body)

        return await self.async_send(MessageType.SET_LIGHT_SHOW, req_body)

    async def async_set_chlorinator_enable(self, pool_id: int, enabled: int | bool) -> None:
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetCHLOREnable"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Enabled", dataType="bool", alias="Data")
        parameter.text = str(int(enabled))

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetCHLOREnable with body: %s", req_body)

        return await self.async_send(MessageType.SET_CHLOR_ENABLE, req_body)

    # This is used to set the ORP target value on a CSAD
    async def async_set_csad_orp_target_level(
        self,
        pool_id: int,
        csad_id: int,
        orp_target: int,
    ) -> None:
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetUICSADORPTargetLevel"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="PoolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="CSADID", dataType="int", alias="EquipmentID")
        parameter.text = str(csad_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="ORPTargetValue", dataType="byte", alias="Data1")
        parameter.text = str(orp_target)

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetUICSADORPTargetLevel with body: %s", req_body)

        return await self.async_send(MessageType.SET_CSAD_ORP_TARGET_LEVEL, req_body)

    # This is used to set the pH target value on a CSAD
    async def async_set_csad_ph_target_value(
        self,
        pool_id: int,
        csad_id: int,
        ph_target: float,
    ) -> None:
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "UISetCSADTargetValue"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="PoolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="CSADID", dataType="int", alias="EquipmentID")
        parameter.text = str(csad_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="TargetValue", dataType="float", alias="Data1")
        parameter.text = str(ph_target)

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending UISetCSADTargetValue with body: %s", req_body)

        return await self.async_send(MessageType.SET_CSAD_TARGET_VALUE, req_body)

    async def async_set_chlorinator_params(
        self,
        pool_id: int,
        equipment_id: int,
        timed_percent: int,
        cell_type: int,
        op_mode: int,
        sc_timeout: int,
        bow_type: int,
        orp_timeout: int,
        cfg_state: int = 3,  # 3 == on, 2 == off
    ) -> None:
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetCHLORParams"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="ChlorID", dataType="int", alias="EquipmentID")
        parameter.text = str(equipment_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="CfgState", dataType="byte", alias="Data1")
        parameter.text = str(cfg_state)
        parameter = ET.SubElement(parameters_element, "Parameter", name="OpMode", dataType="byte", alias="Data2")
        parameter.text = str(op_mode)
        parameter = ET.SubElement(parameters_element, "Parameter", name="BOWType", dataType="byte", alias="Data3")
        parameter.text = str(bow_type)
        parameter = ET.SubElement(parameters_element, "Parameter", name="CellType", dataType="byte", alias="Data4")
        parameter.text = str(cell_type)
        parameter = ET.SubElement(parameters_element, "Parameter", name="TimedPercent", dataType="byte", alias="Data5")
        parameter.text = str(timed_percent)
        parameter = ET.SubElement(parameters_element, "Parameter", name="SCTimeout", dataType="byte", unit="hour", alias="Data6")
        parameter.text = str(sc_timeout)
        parameter = ET.SubElement(parameters_element, "Parameter", name="ORPTimout", dataType="byte", unit="hour", alias="Data7")
        parameter.text = str(orp_timeout)

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetCHLORParams with body: %s", req_body)

        return await self.async_send(MessageType.CHLOR_PARAMS_SET, req_body)

    async def async_set_chlorinator_superchlorinate(
        self,
        pool_id: int,
        equipment_id: int,
        enabled: int | bool,
    ) -> None:
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetUISuperCHLORCmd"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="ChlorID", dataType="int", alias="EquipmentID")
        parameter.text = str(equipment_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="IsOn", dataType="byte", alias="Data1")
        parameter.text = str(int(enabled))

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetUISuperCHLORCmd with body: %s", req_body)

        return await self.async_send(MessageType.CHLOR_SUPER_CHLOR_SET, req_body)

    async def async_restore_idle_state(self) -> None:
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "RestoreIdleState"

        ET.SubElement(body_element, "Parameters")

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending RestoreIdleState with body: %s", req_body)

        return await self.async_send(MessageType.RESTORE_IDLE_STATE, req_body)

    async def async_set_spillover(
        self,
        pool_id: int,
        speed: int,
        is_countdown_timer: bool = False,
        start_time_hours: int = 0,
        start_time_minutes: int = 0,
        end_time_hours: int = 0,
        end_time_minutes: int = 0,
        days_active: int = 0,
        recurring: bool = False,
    ) -> None:
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "SetUISpilloverCmd"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="poolId", dataType="int")
        parameter.text = str(pool_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Speed", dataType="int")
        parameter.text = str(speed)
        parameter = ET.SubElement(parameters_element, "Parameter", name="IsCountDownTimer", dataType="bool")
        parameter.text = str(int(is_countdown_timer))
        parameter = ET.SubElement(parameters_element, "Parameter", name="StartTimeHours", dataType="int")
        parameter.text = str(start_time_hours)
        parameter = ET.SubElement(parameters_element, "Parameter", name="StartTimeMinutes", dataType="int")
        parameter.text = str(start_time_minutes)
        parameter = ET.SubElement(parameters_element, "Parameter", name="EndTimeHours", dataType="int")
        parameter.text = str(end_time_hours)
        parameter = ET.SubElement(parameters_element, "Parameter", name="EndTimeMinutes", dataType="int")
        parameter.text = str(end_time_minutes)
        parameter = ET.SubElement(parameters_element, "Parameter", name="DaysActive", dataType="int")
        parameter.text = str(days_active)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Recurring", dataType="bool")
        parameter.text = str(int(recurring))

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending SetUISpilloverCmd with body: %s", req_body)

        return await self.async_send(MessageType.SET_SPILLOVER_CMD, req_body)

    async def async_set_group_enable(
        self,
        group_id: int,
        enabled: int | bool,
        is_countdown_timer: bool = False,
        start_time_hours: int = 0,
        start_time_minutes: int = 0,
        end_time_hours: int = 0,
        end_time_minutes: int = 0,
        days_active: int = 0,
        recurring: bool = False,
    ) -> None:
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "RunGroupCmd"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="GroupID", dataType="int")
        parameter.text = str(group_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Data", dataType="int")
        parameter.text = str(int(enabled))
        parameter = ET.SubElement(parameters_element, "Parameter", name="IsCountDownTimer", dataType="bool")
        parameter.text = str(int(is_countdown_timer))
        parameter = ET.SubElement(parameters_element, "Parameter", name="StartTimeHours", dataType="int")
        parameter.text = str(start_time_hours)
        parameter = ET.SubElement(parameters_element, "Parameter", name="StartTimeMinutes", dataType="int")
        parameter.text = str(start_time_minutes)
        parameter = ET.SubElement(parameters_element, "Parameter", name="EndTimeHours", dataType="int")
        parameter.text = str(end_time_hours)
        parameter = ET.SubElement(parameters_element, "Parameter", name="EndTimeMinutes", dataType="int")
        parameter.text = str(end_time_minutes)
        parameter = ET.SubElement(parameters_element, "Parameter", name="DaysActive", dataType="int")
        parameter.text = str(days_active)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Recurring", dataType="bool")
        parameter.text = str(int(recurring))

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending RunGroupCmd with body: %s", req_body)

        return await self.async_send(MessageType.RUN_GROUP, req_body)

    async def async_edit_schedule(
        self,
        equipment_id: int,
        data: int,
        action_id: int,
        start_time_hours: int,
        start_time_minutes: int,
        end_time_hours: int,
        end_time_minutes: int,
        days_active: int,
        is_enabled: bool,
        recurring: bool,
    ) -> None:
        """Edit an existing schedule on the Omni.

        Args:
            equipment_id (int): The schedule's system ID (schedule-system-id from MSPConfig), NOT the equipment-id.
            data (int): The data value for the schedule action (e.g., 50 for 50% speed, 1 for on, 0 for off).
            action_id (int): The action/event ID that will be executed (e.g., 164 for SetUIEquipmentCmd).
                Maps to the 'event' field in the schedule. Common values:
                - 164: SetUIEquipmentCmd (turn equipment on/off or set speed)
                - 308: SetStandAloneLightShow
                - 311: SetUISpilloverCmd
            start_time_hours (int): Hour to start the schedule (0-23). Maps to 'start-hour'.
            start_time_minutes (int): Minute to start the schedule (0-59). Maps to 'start-minute'.
            end_time_hours (int): Hour to end the schedule (0-23). Maps to 'end-hour'.
            end_time_minutes (int): Minute to end the schedule (0-59). Maps to 'end-minute'.
            days_active (int): Bitmask of active days. Maps to 'days-active'.
                1=Monday, 2=Tuesday, 4=Wednesday, 8=Thursday, 16=Friday, 32=Saturday, 64=Sunday
                127=All days (1+2+4+8+16+32+64)
            is_enabled (bool): Whether the schedule is enabled. Maps to 'enabled' (0 or 1).
            recurring (bool): Whether the schedule repeats. Maps to 'recurring' (0 or 1).

        Returns:
            None

        Note:
            The schedule's equipment-id (which equipment is controlled) cannot be changed via this call.
            Only the schedule parameters (timing, data, enabled state) can be modified.
        """
        body_element = ET.Element("Request", {"xmlns": XML_NAMESPACE})

        name_element = ET.SubElement(body_element, "Name")
        name_element.text = "EditUIScheduleCmd"

        parameters_element = ET.SubElement(body_element, "Parameters")
        parameter = ET.SubElement(parameters_element, "Parameter", name="EquipmentID", dataType="int")
        parameter.text = str(equipment_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="Data", dataType="int")
        parameter.text = str(data)
        parameter = ET.SubElement(parameters_element, "Parameter", name="ActionID", dataType="int")
        parameter.text = str(action_id)
        parameter = ET.SubElement(parameters_element, "Parameter", name="StartTimeHours", dataType="int")
        parameter.text = str(start_time_hours)
        parameter = ET.SubElement(parameters_element, "Parameter", name="StartTimeMinutes", dataType="int")
        parameter.text = str(start_time_minutes)
        parameter = ET.SubElement(parameters_element, "Parameter", name="EndTimeHours", dataType="int")
        parameter.text = str(end_time_hours)
        parameter = ET.SubElement(parameters_element, "Parameter", name="EndTimeMinutes", dataType="int")
        parameter.text = str(end_time_minutes)
        parameter = ET.SubElement(parameters_element, "Parameter", name="DaysActive", dataType="int")
        parameter.text = str(days_active)
        parameter = ET.SubElement(parameters_element, "Parameter", name="IsEnabled", dataType="bool")
        parameter.text = str(int(is_enabled))
        parameter = ET.SubElement(parameters_element, "Parameter", name="Recurring", dataType="bool")
        parameter.text = str(int(recurring))

        req_body = ET.tostring(body_element, xml_declaration=True, encoding=XML_ENCODING)

        _LOGGER.debug("Sending EditUIScheduleCmd with body: %s", req_body)

        return await self.async_send(MessageType.EDIT_SCHEDULE_CMD, req_body)
