from __future__ import annotations

from enum import Flag, IntEnum, StrEnum, auto

from .util import PrettyEnum, TolerantIntEnum


# OmniAPI Enums
class MessageType(PrettyEnum, IntEnum):
    ACK = 0000
    REQUEST_CONFIGURATION = 1
    SET_FILTER_SPEED = 9
    SET_HEATER = 11
    CHLOR_SUPER_CHLOR_SET = 15
    SET_SOLAR_SETPOINT = 40
    SET_HEATER_MODE = 42
    SET_CHLOR_ENABLE = 121
    SET_HEATER_ENABLE = 147
    CHLOR_PARAMS_SET = 155
    SET_EQUIPMENT = 164
    CREATE_SCHEDULE_CMD = 230
    DELETE_SCHEDULE_CMD = 231
    EDIT_SCHEDULE_CMD = 233
    SET_CSAD_TARGET_VALUE = 253
    SET_CSAD_ENABLED = 259
    SET_CSAD_ORP_TARGET_LEVEL = 281
    GET_TELEMETRY = 300
    GET_ALLALARMLIST = 304
    SET_LIGHT_SHOW = 308
    SET_SPILLOVER_CMD = 311
    RUN_GROUP = 317
    RESTORE_IDLE_STATE = 340
    GET_FILTER_DIAGNOSTIC = 386
    HANDSHAKE = 1000
    MSP_ACK = 1002
    MSP_CONFIGURATIONUPDATE = 1003
    MSP_TELEMETRY_UPDATE = 1004
    MSP_GET_FILTER_SPEED_RESPONSE = 1010
    MSP_CHLOR_MEASUREMENT_RESPONSE = 1163
    MSP_CHLOR_RELAY_POLARITY_RESPONSE = 1174
    MSP_ALARM_LIST_RESPONSE = 1304
    MSP_FILTER_DIAGNOSTIC_INFO_RESPONSE = 1386
    MSP_DIAGNOSTIC_INFO_RESPONSE = 1386
    MSP_LEADMESSAGE = 1998
    MSP_BLOCKMESSAGE = 1999


class ClientType(PrettyEnum, IntEnum):
    XML = 0
    SIMPLE = 1
    OMNI = 3


class OmniType(StrEnum):
    BACKYARD = "Backyard"
    BOW = "BodyOfWater"
    BOW_MSP = "Body-of-water"
    CHLORINATOR = "Chlorinator"
    CHLORINATOR_EQUIP = "Chlorinator-Equipment"
    CSAD = "CSAD"
    CSAD_EQUIP = "CSAD-Equipment"
    CL_LIGHT = "ColorLogic-Light"
    FAVORITES = "Favorites"
    FILTER = "Filter"
    GROUP = "Group"
    GROUPS = "Groups"
    HEATER = "Heater"
    HEATER_EQUIP = "Heater-Equipment"
    PUMP = "Pump"
    RELAY = "Relay"
    SCHE = "sche"
    SCHEDULE = "Schedule"
    SENSOR = "Sensor"
    SYSTEM = "System"
    VALVE_ACTUATOR = "ValveActuator"
    VIRT_HEATER = "VirtualHeater"


# Backyard/BoW
class BackyardState(PrettyEnum, TolerantIntEnum, IntEnum):
    OFF = 0
    ON = 1
    SERVICE_MODE = 2
    CONFIG_MODE = 3
    TIMED_SERVICE_MODE = 4
    MAX = 5


class BodyOfWaterType(PrettyEnum, StrEnum):
    POOL = "BOW_POOL"
    SPA = "BOW_SPA"
    UNCONFIGURED = "BOW_UNCFG"
    BACKYARD_DEVICE = "BOW_BYD"


# Chlorinators
class ChlorinatorStatus(PrettyEnum, Flag):
    """Chlorinator status flags.

    These flags represent the current operational state of the chlorinator
    and can be combined (multiple flags can be active simultaneously).
    """

    ERROR_PRESENT = 1 << 0  # Error present, check chlrError value
    ALERT_PRESENT = 1 << 1  # Alert present, check chlrAlert value
    GENERATING = 1 << 2  # Power is applied to T-Cell (actively chlorinating)
    SYSTEM_PAUSED = 1 << 3  # System processor is pausing chlorination
    LOCAL_PAUSED = 1 << 4  # Local processor is pausing chlorination
    AUTHENTICATED = 1 << 5  # T-Cell is authenticated
    K1_ACTIVE = 1 << 6  # K1 relay is active
    K2_ACTIVE = 1 << 7  # K2 relay is active


class ChlorinatorAlert(PrettyEnum, Flag):
    """Chlorinator alert flags.

    Multi-bit fields are represented by their individual values.
    Use the helper properties on TelemetryChlorinator for semantic interpretation.
    """

    SALT_LOW = 1 << 0  # Salt level is low
    SALT_TOO_LOW = 1 << 1  # Salt level is too low
    HIGH_CURRENT = 1 << 2  # High current alert
    LOW_VOLTAGE = 1 << 3  # Low voltage alert
    CELL_TEMP_LOW = 1 << 4  # Cell water temperature low
    CELL_TEMP_SCALEBACK = 1 << 5  # Cell water temperature scaleback
    # NOTE: if both CELL_TEMP_LOW and CELL_TEMP_SCALEBACK are set, it indicates CELL_TEMP_HIGH
    BOARD_TEMP_HIGH = 1 << 6  # Board temperature high
    BOARD_TEMP_CLEARING = 1 << 7  # Board temperature clearing
    CELL_CLEAN = 1 << 11  # Cell cleaning runtime alert


class ChlorinatorError(PrettyEnum, Flag):
    """Chlorinator error flags.

    Multi-bit fields are represented by their individual values.
    Use the helper properties on TelemetryChlorinator for semantic interpretation.
    """

    CURRENT_SENSOR_SHORT = 1 << 0
    CURRENT_SENSOR_OPEN = 1 << 1
    VOLTAGE_SENSOR_SHORT = 1 << 2
    VOLTAGE_SENSOR_OPEN = 1 << 3
    CELL_TEMP_SENSOR_SHORT = 1 << 4
    CELL_TEMP_SENSOR_OPEN = 1 << 5
    BOARD_TEMP_SENSOR_SHORT = 1 << 6
    BOARD_TEMP_SENSOR_OPEN = 1 << 7
    K1_RELAY_SHORT = 1 << 8
    K1_RELAY_OPEN = 1 << 9
    K2_RELAY_SHORT = 1 << 10
    K2_RELAY_OPEN = 1 << 11
    CELL_ERROR_TYPE = 1 << 12
    CELL_ERROR_AUTH = 1 << 13
    AQUARITE_PCB_ERROR = 1 << 14


# Chlorinator Mode is used in the MSPConfig to represent the desired mode
class ChlorinatorMode(PrettyEnum, StrEnum):
    DISABLED = "CHLOR_OP_MODE_NOT_CONFIG_R"
    TIMED = "CHLOR_OP_MODE_TIMED"
    ORP_AUTO = "CHLOR_OP_MODE_ORP_AUTO"


# Chlorinator Operating Mode is used in the Telemetry to represent the current mode
class ChlorinatorOperatingMode(PrettyEnum, TolerantIntEnum, IntEnum):
    DISABLED = 0
    TIMED = 1
    ORP_AUTO = 2
    ORP_TIMED_RW = 3  # Chlorinator in ORP mode experienced CSAD condition that prevents ORP operation


class ChlorinatorOperatingState(PrettyEnum, TolerantIntEnum, IntEnum):
    WAIT_DEV_READY = 0
    PAUSE = 1
    CONTINUE = 2
    HALT = 3
    TEMP_PAUSE = 4


class ChlorinatorType(PrettyEnum, StrEnum):
    MAIN_PANEL = "CHLOR_TYPE_MAIN_PANEL"
    DISPENSER = "CHLOR_TYPE_DISPENSER"
    AQUA_RITE = "CHLOR_TYPE_AQUA_RITE"
    AQUA_RITE_S3 = "CHLOR_TYPE_AQR_S3"
    EXPANSION_PANEL = "CHLOR_TYPE_EXPANSION_PANEL"


class ChlorinatorDispenserType(PrettyEnum, StrEnum):
    SALT = "SALT_DISPENSING"
    LIQUID = "LIQUID_DISPENSING"
    TABLET = "TABLET_DISPENSING"


class ChlorinatorCellType(PrettyEnum, IntEnum):
    CELL_TYPE_UNKNOWN = 0
    CELL_TYPE_T3 = 1
    CELL_TYPE_T5 = 2
    CELL_TYPE_T9 = 3
    CELL_TYPE_T15 = 4
    CELL_TYPE_T15_LS = 5
    CELL_TYPE_TCELLS315 = 6
    CELL_TYPE_TCELLS325 = 7
    CELL_TYPE_TCELLS340 = 8
    CELL_TYPE_LIQUID = 9
    CELL_TYPE_TABLET = 10


# Lights
class ColorLogicSpeed(PrettyEnum, IntEnum):
    ONE_SIXTEENTH = 0
    ONE_EIGHTH = 1
    ONE_QUARTER = 2
    ONE_HALF = 3
    ONE_TIMES = 4
    TWO_TIMES = 5
    FOUR_TIMES = 6
    EIGHT_TIMES = 7
    SIXTEEN_TIMES = 8


class ColorLogicBrightness(PrettyEnum, IntEnum):
    TWENTY_PERCENT = 0
    FOURTY_PERCENT = 1
    SIXTY_PERCENT = 2
    EIGHTY_PERCENT = 3
    ONE_HUNDRED_PERCENT = 4


class ColorLogicSpecialEffect(PrettyEnum, IntEnum):
    NO_EFFECT = 0
    FLICKER = 1


type LightShows = ColorLogicShow25 | ColorLogicShow40 | ColorLogicShowUCL | ColorLogicShowUCLV2 | PentairShow | ZodiacShow


class ColorLogicShow25(PrettyEnum, IntEnum):
    VOODOO_LOUNGE = 0
    DEEP_BLUE_SEA = 1
    AFTERNOON_SKY = 2
    EMERALD = 3
    SANGRIA = 4
    CLOUD_WHITE = 5
    TWILIGHT = 6
    TRANQUILITY = 7
    GEMSTONE = 8
    USA = 9
    MARDI_GRAS = 10
    COOL_CABARET = 11


class ColorLogicShow40(PrettyEnum, IntEnum):
    VOODOO_LOUNGE = 0
    DEEP_BLUE_SEA = 1
    AFTERNOON_SKY = 2
    EMERALD = 3
    SANGRIA = 4
    CLOUD_WHITE = 5
    TWILIGHT = 6
    TRANQUILITY = 7
    GEMSTONE = 8
    USA = 9
    MARDI_GRAS = 10
    COOL_CABARET = 11


class ColorLogicShowUCL(PrettyEnum, IntEnum):
    VOODOO_LOUNGE = 0
    DEEP_BLUE_SEA = 1
    ROYAL_BLUE = 2
    AFTERNOON_SKY = 3
    AQUA_GREEN = 4
    EMERALD = 5
    CLOUD_WHITE = 6
    WARM_RED = 7
    FLAMINGO = 8
    VIVID_VIOLET = 9
    SANGRIA = 10
    TWILIGHT = 11
    TRANQUILITY = 12
    GEMSTONE = 13
    USA = 14
    MARDI_GRAS = 15
    COOL_CABARET = 16


class ColorLogicShowUCLV2(PrettyEnum, IntEnum):
    VOODOO_LOUNGE = 0
    DEEP_BLUE_SEA = 1
    ROYAL_BLUE = 2
    AFTERNOON_SKY = 3
    AQUA_GREEN = 4
    EMERALD = 5
    CLOUD_WHITE = 6
    WARM_RED = 7
    FLAMINGO = 8
    VIVID_VIOLET = 9
    SANGRIA = 10
    TWILIGHT = 11
    TRANQUILITY = 12
    GEMSTONE = 13
    USA = 14
    MARDI_GRAS = 15
    COOL_CABARET = 16
    #### The below options only work on lights that support OmniDirect / V2-Active in MSPConfig
    YELLOW = 17
    ORANGE = 18
    GOLD = 19
    MINT = 20
    TEAL = 21
    BURNT_ORANGE = 22
    PURE_WHITE = 23
    CRISP_WHITE = 24
    WARM_WHITE = 25
    BRIGHT_YELLOW = 26


class PentairShow(PrettyEnum, IntEnum):
    SAM = 0
    PARTY = 1
    ROMANCE = 2
    CARIBBEAN = 3
    AMERICAN = 4
    CALIFORNIA_SUNSET = 5
    ROYAL = 6
    BLUE = 7
    GREEN = 8
    RED = 9
    WHITE = 10
    MAGENTA = 11


class ZodiacShow(PrettyEnum, IntEnum):
    ALPINE_WHITE = 0
    SKY_BLUE = 1
    COBALT_BLUE = 2
    CARIBBEAN_BLUE = 3
    SPRING_GREEN = 4
    EMERALD_GREEN = 5
    EMERALD_ROSE = 6
    MAGENTA = 7
    VIOLET = 8
    SLOW_COLOR_SPLASH = 9
    FAST_COLOR_SPLASH = 10
    AMERICA_THE_BEAUTIFUL = 11
    FAT_TUESDAY = 12
    DISCO_TECH = 13


class ColorLogicPowerState(PrettyEnum, TolerantIntEnum, IntEnum):
    OFF = 0
    WAIT_POWER_DOWN = 1
    RESETTING = 2
    SHOW_ADVANCE = 3
    STARTING_APP = 4
    ON = 6
    POWER_DOWN = 7


class ColorLogicLightType(PrettyEnum, StrEnum):
    UCL = "COLOR_LOGIC_UCL"
    FOUR_ZERO = "COLOR_LOGIC_4_0"
    TWO_FIVE = "COLOR_LOGIC_2_5"
    SAM = "COLOR_LOGIC_SAM"
    PENTAIR_COLOR = "CL_P_COLOR"
    ZODIAC_COLOR = "CL_Z_COLOR"
    WATER_BOWL = "CL_WATER_BOWL"

    def __str__(self) -> str:
        """Return the string representation of the ColorLogicLightType."""
        return ColorLogicLightType[self.name].value


class CSADType(PrettyEnum, StrEnum):
    ACID = "ACID"
    CO2 = "CO2"


class CSADEquipmentType(PrettyEnum, StrEnum):
    AQL_CHEM = "AQL-CHEM"


# Chemistry Sense and Dispense
class CSADStatus(PrettyEnum, TolerantIntEnum, IntEnum):
    NOT_DISPENSING = 0
    DISPENSING = 1


class CSADMode(PrettyEnum, TolerantIntEnum, IntEnum):
    OFF = 0
    AUTO = 1
    FORCED_ON = 2
    MONITORING = 3
    DISPENSE_OFF = 4


# Filters
class FilterState(PrettyEnum, TolerantIntEnum, IntEnum):
    OFF = 0
    ON = 1
    PRIMING = 2
    WAITING_TO_TURN_OFF = 3
    WAITING_TO_TURN_OFF_MANUAL = 4
    HEATER_EXTEND = 5
    COOL_DOWN_MODE = 6
    SUSPENDED = 7
    CSAD_EXTEND = 8
    SUPERCHLORINATE = 9
    FORCE_PRIMING = 10
    WAITING_FOR_PUMP_TO_TURN_OFF = 11
    WAITING_TO_CHANGE_VALVES = 12


class FilterType(PrettyEnum, StrEnum):
    VARIABLE_SPEED = "FMT_VARIABLE_SPEED_PUMP"
    DUAL_SPEED = "FMT_DUAL_SPEED"
    SINGLE_SPEED = "FMT_SINGLE_SPEED"


class FilterValvePosition(PrettyEnum, TolerantIntEnum, IntEnum):
    POOL_ONLY = 1
    SPA_ONLY = 2
    SPILLOVER = 3
    LOW_PRIO_HEAT = 4
    HIGH_PRIO_HEAT = 5


class FilterWhyOn(PrettyEnum, TolerantIntEnum, IntEnum):
    OFF = 0
    NO_WATER_FLOW = 1
    COOLDOWN = 2
    CSAD_EXTEND = 3
    HEATER_EXTEND = 4
    PAUSE = 5
    OFF_VALVE_CHANGING = 6
    FORCE_HIGH_SPEED = 7
    EXTERNAL_INTERLOCK = 8
    SUPER_CHLORINATE = 9
    COUNTDOWN_TIMER = 10
    MANUAL_ON = 11
    MANUAL_SPILLOVER = 12
    TIMED_SPILLOVER = 13
    TIMED_EVENT = 14
    FREEZE_PROTECT = 15
    SET_POOL_SPA_SPILLOVER = 16
    SPILLOVER_COUNTDOWN_TIMER = 17
    GROUP_COMMAND = 18
    SPILLOVER_INTERLOCK = 19
    MAX_VALUE = 20
    UNKNOWN_1 = 21  # https://github.com/cryptk/python-omnilogic-local/issues/101
    UNKNOWN_2 = 22  # https://github.com/cryptk/python-omnilogic-local/issues/101


class FilterSpeedPresets(PrettyEnum, StrEnum):
    LOW = auto()
    MEDIUM = auto()
    HIGH = auto()


# Groups
class GroupState(PrettyEnum, TolerantIntEnum, IntEnum):
    OFF = 0
    ON = 1


# Heaters
class HeaterState(PrettyEnum, TolerantIntEnum, IntEnum):
    OFF = 0
    ON = 1
    PAUSE = 2
    OFF_COOL_DOWN = 3


class HeaterType(PrettyEnum, StrEnum):
    GAS = "HTR_GAS"
    HEAT_PUMP = "HTR_HEAT_PUMP"
    SOLAR = "HTR_SOLAR"
    ELECTRIC = "HTR_ELECTRIC"
    GEOTHERMAL = "HTR_GEOTHERMAL"
    SMART = "HTR_SMART"
    CHILLER = "HTR_CHILLER"
    SMART_HEAT_PUMP = "HTR_SMART_HEAT_PUMP"
    SMART_VSHP = "HTR_SMART_VSHP"
    SMART_GAS = "HTR_SMART_GAS"
    TEST_HEATER = "HTR_TEST_HEATER"


class HeaterMode(PrettyEnum, TolerantIntEnum, IntEnum):
    HEATING = 0
    COOLING = 1
    AUTO = 2
    OFF = 3  # https://github.com/cryptk/haomnilogic-local/issues/172


class HeaterWhyOn(PrettyEnum, TolerantIntEnum, IntEnum):
    NO_MESSAGE = 0
    STOP_HEATER = 1
    BOOST = 2
    MANUAL_ON = 3
    ON_EVENT = 4
    COOLING = 5
    SET_CUR_SET_POINT = 6
    PAUSE = 7
    RESUME = 8
    SET_HEATER_SCHEDULE = 9
    RESTORE_HEATER_SETPOINT = 10
    STOP_COOL_DOWN = 11
    SET_SOLAR_SET_POINT = 12
    SET_SOLAR_SCHEDULE = 13
    RESTORE_SOLAR_SETPOINT = 14
    SET_HEATER_MODE = 15


# Pumps
class PumpState(PrettyEnum, TolerantIntEnum, IntEnum):
    OFF = 0
    ON = 1
    ON_FREEZE_PROTECT = 2  # This is an assumption that 2 means freeze protect, ref: https://github.com/cryptk/haomnilogic-local/issues/147
    OFF_FOR_VALVES_CHANGING = 3  # We assume this value exists as we have evidence of a state of 4 existing
    PRIMING = 4  # https://github.com/cryptk/haomnilogic-local/issues/223
    UNUSED = 5
    WAITING_FOR_INTERLOCK = 6
    PAUSED = 7


class PumpType(PrettyEnum, StrEnum):
    SINGLE_SPEED = "PMP_SINGLE_SPEED"
    DUAL_SPEED = "PMP_DUAL_SPEED"
    VARIABLE_SPEED = "PMP_VARIABLE_SPEED_PUMP"


class PumpWhyOn(PrettyEnum, TolerantIntEnum, IntEnum):
    NO_MESSAGE = 0
    FREEZE_PROTECT = 1
    INTERLOCK = 2
    GROUP_ON = 3
    GROUP_OFF = 4
    MANUAL_OFF = 5
    COUNTDOWN_DONE = 6
    END_SCHEDULE = 7
    MANUAL_ON = 8
    COUNTDOWN_TIMER = 9
    SCHEDULE_ON = 10


class PumpFunction(PrettyEnum, StrEnum):
    PUMP = "PMP_PUMP"
    WATER_FEATURE = "PMP_WATER_FEATURE"
    CLEANER = "PMP_CLEANER"
    WATER_SLIDE = "PMP_WATER_SLIDE"
    WATERFALL = "PMP_WATERFALL"
    LAMINARS = "PMP_LAMINARS"
    FOUNTAIN = "PMP_FOUNTAIN"
    JETS = "PMP_JETS"
    BLOWER = "PMP_BLOWER"
    ACCESSORY = "PMP_ACCESSORY"
    CLEANER_PRESSURE = "PMP_CLEANER_PRESSURE"
    CLEANER_SUCTION = "PMP_CLEANER_SUCTION"
    CLEANER_ROBOTIC = "PMP_CLEANER_ROBOTIC"
    CLEANER_IN_FLOOR = "PMP_CLEANER_IN_FLOOR"
    WATER_BOWL = "PMP_WATER_BOWL"


class PumpSpeedPresets(PrettyEnum, StrEnum):
    LOW = auto()
    MEDIUM = auto()
    HIGH = auto()


# Relays
class RelayFunction(PrettyEnum, StrEnum):
    WATER_FEATURE = "RLY_WATER_FEATURE"
    LIGHT = "RLY_LIGHT"
    BACKYARD_LIGHT = "RLY_BACKYARD_LIGHT"
    POOL_LIGHT = "RLY_POOL_LIGHT"
    CLEANER = "RLY_CLEANER"
    WATER_SLIDE = "RLY_WATER_SLIDE"
    WATERFALL = "RLY_WATERFALL"
    LAMINARS = "RLY_LAMINARS"
    FOUNTAIN = "RLY_FOUNTAIN"
    FIREPIT = "RLY_FIREPIT"
    JETS = "RLY_JETS"
    BLOWER = "RLY_BLOWER"
    ACCESSORY = "RLY_ACCESSORY"
    CLEANER_PRESSURE = "RLY_CLEANER_PRESSURE"
    CLEANER_SUCTION = "RLY_CLEANER_SUCTION"
    CLEANER_ROBOTIC = "RLY_CLEANER_ROBOTIC"
    CLEANER_IN_FLOOR = "RLY_CLEANER_IN_FLOOR"
    WATER_BOWL = "RLY_WATER_BOWL"


class RelayState(PrettyEnum, TolerantIntEnum, IntEnum):
    # NOTE: Valve actuators are actually relays, so we reuse the RelayState enum for them as well
    OFF = 0
    ON = 1
    ON_FREEZE_PROTECT = 2
    WAITING_FOR_INTERLOCK = 3
    PAUSED = 4
    WAITING_FOR_FILTER = 5
    STATE_MAX_ENTRY = 6


class RelayType(PrettyEnum, StrEnum):
    VALVE_ACTUATOR = "RLY_VALVE_ACTUATOR"
    HIGH_VOLTAGE = "RLY_HIGH_VOLTAGE_RELAY"
    LOW_VOLTAGE = "RLY_LOW_VOLTAGE_RELAY"
    SMART_VALVE_ACTUATOR = "RLY_SMART_VALVE_ACTUATOR"


class RelayWhyOn(PrettyEnum, TolerantIntEnum, IntEnum):
    # NOTE: Valve actuators are actually relays, so we reuse the RelayWhyOn enum for them as well
    NO_MESSAGE = 0
    MANUAL_OFF = 1
    COUNTDOWN_DONE = 2
    END_SCHEDULE = 3
    GROUP_OFF = 4
    MANUAL_ON = 5
    COUNTDOWN_TIMER = 6
    SCHEDULE_ON = 7
    GROUP_ON = 8
    FREEZE_PROTECT = 9
    INTERLOCK = 10


# Sensors
class SensorType(PrettyEnum, StrEnum):
    WATER_TEMP = "SENSOR_WATER_TEMP"
    AIR_TEMP = "SENSOR_AIR_TEMP"
    FLOW = "SENSOR_FLOW"
    SOLAR_TEMP = "SENSOR_SOLAR_TEMP"
    ORP = "SENSOR_ORP"
    EXT_INPUT = "SENSOR_EXT_INPUT"


class SensorUnits(PrettyEnum, StrEnum):
    FAHRENHEIT = "UNITS_FAHRENHEIT"
    CELSIUS = "UNITS_CELSIUS"
    PPM = "UNITS_PPM"
    GRAMS_PER_LITER = "UNITS_GRAMS_PER_LITER"
    MILLIVOLTS = "UNITS_MILLIVOLTS"
    ACTIVE_INACTIVE = "UNITS_ACTIVE_INACTIVE"
    NO_UNITS = "UNITS_NO_UNITS"
    ADC = "UNITS_ADC"


# Schedules
class ScheduleDaysActive(PrettyEnum, Flag):
    MONDAY = 1 << 0
    TUESDAY = 1 << 1
    WEDNESDAY = 1 << 2
    THURSDAY = 1 << 3
    FRIDAY = 1 << 4
    SATURDAY = 1 << 5
    SUNDAY = 1 << 6
