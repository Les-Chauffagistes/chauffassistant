"""Verified GraphQL contracts shared with the original firmware adapters."""

READ_CONFIG = "query { bosminer { config { __typename ... on BosminerConfig { tempControl { mode targetTemp hotTemp dangerousTemp } fanControl { immersionModeEnabled minFans speed } autotuning { enabled mode powerTarget } } } metadata { fanControl { speed { default } minFans { default } immersionModeEnabled { default } } tempControl { modeDefault targetTemp { default } hotTemp { default } dangerousTemp { default } } autotuning { modeDefault powerTarget { min max } } } } }"
READ_IDENTITY = "query { bos { info { version { full } } } bosminer { info { modelName } } }"
