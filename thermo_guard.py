#!/usr/bin/env python3
"""Room Temp — thermo guard: bedroom sensor -> bedroom AC.

Rules (defaults, all overridable by environment):
  ON   when temperature >= THERMO_ON_AT  (25.0 C) and the AC is off
       -> set THERMO_SETPOINT (22 C), mode = cool, power on
  OFF  when temperature <= THERMO_OFF_AT (23.0 C) and the AC is on
       AND the guard itself turned it on (tracked in state.json)

The 2-degree gap between ON and OFF is hysteresis: it stops the AC from
flapping on/off every few minutes around a single threshold. The guard
only ever switches off what it switched on — a manually started AC is
left alone.

Run it on a schedule (cron, systemd timer, or the bundled n8n workflow)
every 15-30 minutes. Every run appends one line to log.txt.

Optional Telegram notification on every ON/OFF:
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
"""
import json, os, subprocess, sys, urllib.request, urllib.parse, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, 'state.json')
LOG = os.path.join(HERE, 'log.txt')
TUYA = os.environ.get('TUYA_PY', os.path.join(HERE, 'tuya.py'))
SENSOR = os.environ.get('THERMO_SENSOR', 'sensor_bedroom')
AC = os.environ.get('THERMO_AC', 'ac_room')
ON_AT = float(os.environ.get('THERMO_ON_AT', '25.0'))
OFF_AT = float(os.environ.get('THERMO_OFF_AT', '23.0'))
SETPOINT = int(os.environ.get('THERMO_SETPOINT', '22'))

def tuya(*args):
    out = subprocess.run(['python3', TUYA, *args], capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(f'tuya {args} failed: {out.stderr.strip()[:200]}')
    return out.stdout.strip()

def status(alias):
    return {i['code']: i['value'] for i in json.loads(tuya('status', alias))}

def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return {'auto_on': False}

def save_state(s):
    tmp = STATE + '.tmp'
    json.dump(s, open(tmp, 'w'))
    os.replace(tmp, STATE)

def log(msg):
    ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f'{ts} {msg}'
    print(line)
    with open(LOG, 'a') as f:
        f.write(line + '\n')

def notify(text):
    token, chat = os.environ.get('TELEGRAM_BOT_TOKEN'), os.environ.get('TELEGRAM_CHAT_ID')
    if not token or not chat:
        return
    try:
        data = urllib.parse.urlencode({'chat_id': chat, 'text': text}).encode()
        req = urllib.request.Request(f'https://api.telegram.org/bot{token}/sendMessage', data=data)
        urllib.request.urlopen(req, timeout=15).read()
    except Exception as e:
        log(f'notify failed: {e}')

def main():
    state = load_state()
    test = os.environ.get('THERMO_TEST_TEMP')
    if test:
        temp = float(test)
    else:
        # wsdcg sensors report temperature in tenths of a degree
        temp = status(SENSOR)['va_temperature'] / 10.0
    power = str(status(AC)['power'])
    action = 'none'
    if temp >= ON_AT and power == '0':
        tuya('set', AC, 'temp', str(SETPOINT))
        tuya('set', AC, 'mode', '0')  # 0 = cool on Tuya infrared ACs
        tuya('on', AC)
        state['auto_on'] = True
        action = f'ON setpoint {SETPOINT}'
        notify(f'\U0001F321 Room Temp: AC ON — room at {temp:.1f}°C, setpoint {SETPOINT}°C')
    elif temp <= OFF_AT and power == '1' and state.get('auto_on'):
        tuya('off', AC)
        state['auto_on'] = False
        action = 'OFF'
        notify(f'✅ Room Temp: AC OFF — room cooled to {temp:.1f}°C')
    if power == '0' and action == 'none':
        state['auto_on'] = False
    save_state(state)
    log(f'temp={temp:.1f} power={power} auto_on={state["auto_on"]} action={action}')

if __name__ == '__main__':
    main()
