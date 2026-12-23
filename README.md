# WeGo Assist

WeGo Assist is a Home Assistant custom conversation integration for local AI
models served by WeGo AI Studio or LM Studio.

It connects Home Assistant directly to the selected local server's OpenAI-compatible API and
uses Home Assistant's native Assist LLM API for device control, current state
queries, and other Home Assistant tools.

## Features

- Local AI conversation through WeGo AI Studio or LM Studio
- Home Assistant native Assist tool support
- Device control and live Home Assistant state queries
- Configurable AI server URL, optional Bearer API key and conversation model
- Live model discovery from the selected server
- AI server connection and loaded-model diagnostics
- AI timing, payload, tool-call, and iteration diagnostics
- Configurable request and AI response timeouts
- Optional metadata-only debug logging
- Home Assistant UI configuration
- Voice-controlled wake-up alarms using Home Assistant scripts and automations

## Requirements

- Home Assistant 2026.9-era LLM APIs
- WeGo AI Studio or LM Studio with its local API server enabled
- A model capable of reliable tool/function calling is recommended

WeGo Assist has primarily been developed and tested with Qwen3 8B.

## Installation

### HACS

In HACS, add this repository as a custom repository:

    https://github.com/WeGoWireless/wego-assist

Select **Integration** as the repository type, then install **WeGo Assist**.

Restart Home Assistant after installation.

Then go to **Settings -> Devices & services -> Add Integration** and search
for **WeGo Assist**.

### Manual Installation

Copy:

    custom_components/wego_assist/

from this repository to:

    /config/custom_components/wego_assist/

Restart Home Assistant, then add **WeGo Assist** from
**Settings -> Devices & services -> Add Integration**.

No `configuration.yaml` entry is required.

## Upgrade from 0.2.0 and configuration

Back up the existing custom component. Update through HACS or replace the files in
`/config/custom_components/wego_assist` with the complete integration from this release,
then restart Home Assistant.
Do not remove the existing integration entry or voice pipeline. Existing
stored URL/model keys, unique entity IDs and the conversation agent are retained.

In Settings > Devices & services > WeGo Assist > Configure:

1. Enter the desired OpenAI-compatible URL, e.g. WeGo AI Studio:
   `http://192.168.1.100:1235/v1` (not llama.cpp port 18080).
2. Paste the Studio API token in the optional API key field. In Studio,
   allow the actual Home Assistant source IPv4 on the API Server tab.
   If you deliberately exempted that exact IP you may instead leave the key blank.
3. Keep your request/AI timeouts and debug option as desired.
4. Submit. The integration requests /models from the new endpoint with
   the supplied credentials and offers the available model IDs.
5. Choose **wego-local** for Studio, or an installed LM Studio model ID.
   Save. The integration reloads to apply changes.

For LM Studio, use e.g. `http://192.168.1.100:1234/v1` and its API key only
if required. Leave a blank key when the server does not require one.
A blank field retains the old key only for the unchanged URL;
check **Clear saved API key** to remove it. A URL change never automatically
reuses the saved token. New passwords are masked in the form but stored in
Home Assistant's local configuration, not encrypted by this integration.
Do not post configuration backups, keys or screenshots showing the token.
HTTP is not encrypted on the LAN; keep it private and firewall-restricted.

A selected model must remain available. WeGo AI Studio exposes the manually
loaded model as wego-local; choosing that name does not load another GGUF.
LM Studio retains available/loaded model diagnostics through its optional
native API; other compatible servers may report loaded-model status unknown.

When testing voice, ask time first, then a public current-information question
(e.g. latest Home Assistant release with sources) with Studio's API web search
enabled. Confirm the Studio Web Search tab shows the request. Test a read-only
Home Assistant state question before a device command. Existing voice tool,
wake-up alarm routing, and iteration limits remain in the integration.

## Voice Assistants

WeGo Assist can be selected as the conversation agent for a Home Assistant
voice assistant pipeline. Speech-to-text and text-to-speech remain handled
by the services selected in the Home Assistant voice pipeline.

## Home Assistant Tools

WeGo Assist uses Home Assistant's native Assist LLM API and exposure rules.
The exact tools available depend on Home Assistant and the entities exposed
to Assist.

Compatible models can use these tools to read live states, control devices
and lights, work with timers, obtain date and time information, and use
other capabilities provided by Home Assistant.

## Wake-Up Alarm Setup

WeGo Assist 0.2.0 includes support for voice-controlled wake-up alarms using
Home Assistant helpers, scripts, and an automation.

The alarm itself is stored and scheduled by Home Assistant rather than by the
AI model. WeGo Assist passes the originating Home Assistant Voice device to
the alarm script so the alarm can sound on the same Voice satellite that
received the request.

Example voice commands include:

- "Wake me up at 6:30 tomorrow."
- "Wake me up in 10 minutes."
- "Set an alarm for 7 AM."
- "Stop my alarm."
- "Do I have any wake-up alarms set?"

The current implementation supports one wake-up alarm at a time.

### Required Helpers

Create the following three Home Assistant helpers.

#### Wake Up Alarm

Create a **Date and/or time** helper:

- Name: `Wake Up Alarm`
- Entity ID: `input_datetime.wake_up_alarm`
- Date: enabled
- Time: enabled

#### Wake Up Alarm Device

Create a **Text** helper:

- Name: `Wake Up Alarm Device`
- Entity ID: `input_text.wake_up_alarm_device`
- Maximum length: `100`

This stores the Home Assistant device ID of the Voice satellite that requested
the alarm.

#### Wake Up Alarm Active

Create a **Toggle** helper:

- Name: `Wake Up Alarm Active`
- Entity ID: `input_boolean.wake_up_alarm_active`
- Restore the previous state after Home Assistant restarts

This helper controls whether the alarm is active and is also used to stop the
repeating alarm.

### Set Wake Up Alarm Script

Create a Home Assistant script named **Set Wake Up Alarm** with two fields:

- `alarm_date_and_time` — required Date and time selector
- `alarm_device` — required Text selector

Use the following sequence:

```yaml
alias: Set Wake Up Alarm
description: Sets the wake up alarm
fields:
  alarm_date_and_time:
    name: Alarm date and time
    required: true
    selector:
      datetime: {}
  alarm_device:
    name: Alarm device
    required: true
    selector:
      text: {}
sequence:
  - action: input_datetime.set_datetime
    target:
      entity_id: input_datetime.wake_up_alarm
    data:
      datetime: "{{ alarm_date_and_time }}"

  - action: input_text.set_value
    target:
      entity_id: input_text.wake_up_alarm_device
    data:
      value: "{{ alarm_device }}"

  - action: input_boolean.turn_on
    target:
      entity_id: input_boolean.wake_up_alarm_active

mode: single
```

When exposed to Assist, Home Assistant provides this script to WeGo Assist as
the `script__set_wake_up_alarm` LLM tool.

WeGo Assist removes `alarm_device` from the tool schema presented to the AI
model and supplies the originating Voice device ID itself. This prevents the
model from having to determine which Voice device should sound the alarm.

### Stop Wake Up Alarm Script

Create a Home Assistant script named **Stop Wake Up Alarm**:

```yaml
alias: Stop Wake Up Alarm
description: Stops the active wake up alarm
sequence:
  - action: input_boolean.turn_off
    target:
      entity_id: input_boolean.wake_up_alarm_active
mode: single
```

When exposed to Assist, this becomes the
`script__stop_wake_up_alarm` LLM tool.

Turning off `input_boolean.wake_up_alarm_active` also causes the repeating
alarm automation to stop.

### Get Wake Up Alarm Script

Create a Home Assistant script named **Get Wake Up Alarm**:

```yaml
alias: Get Wake Up Alarm
description: Returns the currently configured wake up alarm

sequence:
  - variables:
      alarm_status:
        active: "{{ is_state('input_boolean.wake_up_alarm_active', 'on') }}"
        date_time: "{{ states('input_datetime.wake_up_alarm') }}"

  - stop: Wake up alarm status
    response_variable: alarm_status

mode: single
```

This lets WeGo Assist answer questions such as:

> "Do I have any wake-up alarms set?"

The script returns both the active state and configured alarm date/time to the
conversation agent.

### Wake Up Alarm Automation

Create a Home Assistant automation named **Wake Up Alarm**:

```yaml
alias: Wake Up Alarm
description: Repeatedly announce a wake up alarm on the Voice device that set it
triggers:
  - trigger: time
    at: input_datetime.wake_up_alarm

conditions:
  - condition: state
    entity_id: input_boolean.wake_up_alarm_active
    state: "on"

actions:
  - variables:
      alarm_device_id: "{{ states('input_text.wake_up_alarm_device') }}"
      alarm_satellite: >-
        {{ device_entities(alarm_device_id)
           | select('match', '^assist_satellite\.')
           | list
           | first
           | default('') }}

  - condition: template
    value_template: "{{ alarm_satellite != '' }}"

  - repeat:
      while:
        - condition: state
          entity_id: input_boolean.wake_up_alarm_active
          state: "on"
      sequence:
        - action: assist_satellite.announce
          target:
            entity_id: "{{ alarm_satellite }}"
          data:
            message: "Wake up. Your alarm is going off."
            preannounce: true

        - delay:
            seconds: 10

mode: restart
```

The automation converts the stored Home Assistant device ID into that device's
`assist_satellite` entity and announces the alarm on that satellite.

The announcement repeats every 10 seconds until
`input_boolean.wake_up_alarm_active` is turned off.

### Expose the Alarm Scripts to Assist

The following scripts must be exposed to Home Assistant Assist:

- **Set Wake Up Alarm**
- **Stop Wake Up Alarm**
- **Get Wake Up Alarm**

In Home Assistant, open each script's Voice Assistant settings and enable
**Expose** for **Assist**.

The Home Assistant Voice satellite must also be available to Assist.

If one of the scripts is not exposed, Home Assistant will not provide its tool
to WeGo Assist.

### Relative Alarm Times

For relative requests such as:

> "Wake me up in 10 minutes."

or:

> "Wake me up tomorrow at 6:30."

WeGo Assist instructs the AI model to first use Home Assistant's date/time tool
to obtain the current local date and time. The model then resolves the request
to an absolute date/time before calling the wake-up alarm script.

This prevents the local AI model from guessing the current date or time.

## Diagnostics

WeGo Assist provides diagnostic entities for AI server connectivity, latency,
available and loaded models, AI response timing, request and conversation
payload sizes, message and tool counts, tool calls, iterations, and the last
Home Assistant tool used.

## Debug Logging

Optional debug logging records additional metadata including iterations, tool
names, response metadata, and timing. These metadata messages do not
intentionally log Home Assistant tool arguments or entity state values.

## Status

WeGo Assist is currently version **0.3.0** and should be considered
experimental. It is being developed against Home Assistant 2026.9-era LLM
APIs, which may change in future Home Assistant releases.

## License

MIT License
