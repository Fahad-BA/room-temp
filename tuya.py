#!/usr/bin/env python3
"""Room Temp — Tuya Cloud caller.

Talks to the Tuya Cloud OpenAPI (HMAC-SHA256 signed) to read and control
Tuya devices: Wi-Fi IR blasters and the virtual devices they create
(infrared AC / TV remotes), plus Wi-Fi temperature & humidity sensors.

Configuration is via environment variables (nothing secret in code):
  TUYA_CLIENT_ID   Access ID of your Tuya IoT cloud project
  TUYA_SECRET      Access Secret — or keep it in a file (see TUYA_SECRET_FILE)
  TUYA_SECRET_FILE Path to a file containing only the secret
                   (default: ~/.tuya/secret)
  TUYA_UID         Your Tuya app account UID (needed for `devices`)
  TUYA_BASE        API endpoint for your project's data center
                   (default: https://openapi.tuyaeu.com — EU)

Usage:
  tuya.py devices                      list every device on the account
  tuya.py status <alias>               print the device's status objects
  tuya.py on|off <alias>               power via the device's 'switch' function
  tuya.py set <alias> <code> <json-value>
  tuya.py burst <alias> <code> <json-value> <count> [gap_ms]

Aliases are friendly names for device IDs — edit DEVICES below with the
IDs from `tuya.py devices`.
"""
import hashlib, hmac, json, os, sys, time, urllib.request, uuid

CLIENT_ID = os.environ.get("TUYA_CLIENT_ID", "")
BASE = os.environ.get("TUYA_BASE", "https://openapi.tuyaeu.com")
UID = os.environ.get("TUYA_UID", "")

def _secret():
    if os.environ.get("TUYA_SECRET"):
        return os.environ["TUYA_SECRET"]
    path = os.path.expanduser(os.environ.get("TUYA_SECRET_FILE", "~/.tuya/secret"))
    return open(path).read().strip()

SECRET = _secret()

DEVICES = {
    "ac_room": "bfxxxxxxxxxxxxxxxxxxxxxx",        # bedroom AC (infrared_ac, via ir_room)
    "ac_hall": "bfxxxxxxxxxxxxxxxxxxxxxx",        # living-room AC (infrared_ac, via ir_hall)
    "tv": "bfxxxxxxxxxxxxxxxxxxxxxx",             # TV (infrared_tv, via ir_hall)
    "ir_room": "bfxxxxxxxxxxxxxxxxxxxxxx",        # bedroom IR blaster (category: wnykq)
    "ir_hall": "bfxxxxxxxxxxxxxxxxxxxxxx",        # living-room IR blaster (category: wnykq)
    "sensor_bedroom": "bfxxxxxxxxxxxxxxxxxxxxxx", # bedroom temp/humidity sensor (category: wsdcg)
}

def _sign(path, method, body, token):
    t = str(int(time.time() * 1000))
    nonce = uuid.uuid4().hex
    sts = "\n".join([method, hashlib.sha256(body.encode()).hexdigest(), "", path])
    msg = CLIENT_ID + token + t + nonce + sts
    s = hmac.new(SECRET.encode(), msg.encode(), hashlib.sha256).hexdigest().upper()
    h = {"client_id": CLIENT_ID, "sign": s, "t": t, "nonce": nonce, "sign_method": "HMAC-SHA256"}
    if token:
        h["access_token"] = token
    return h

def call(path, method="GET", body="", token=""):
    data = body.encode() if body else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={**_sign(path, method, body, token), "Content-Type": "application/json"})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read())
        except Exception as e:
            last = e
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    raise last


TOKEN_CACHE = os.path.expanduser("~/.tuya/token.json")

def get_token(force=False):
    if not force:
        try:
            c = json.load(open(TOKEN_CACHE))
            if c["expire_at"] - time.time() > 300:
                return c["access_token"]
        except Exception:
            pass
    r = call("/v1.0/token?grant_type=1")
    assert r.get("success"), r
    res = r["result"]
    try:
        tmp = TOKEN_CACHE + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"access_token": res["access_token"], "expire_at": time.time() + res.get("expire_time", 7200)}, f)
        os.chmod(tmp, 0o600)
        os.replace(tmp, TOKEN_CACHE)
    except Exception:
        pass
    return res["access_token"]

def api(path, method="GET", body="", tok=None):
    last = None
    for attempt in range(3):
        if tok is None or attempt == 2:
            tok = get_token(force=(attempt == 2))
        try:
            r = call(path, method=method, body=body, token=tok)
        except Exception as e:
            last = e
            time.sleep(2 * (attempt + 1))
            continue
        if r.get("success"):
            return r
        last = r
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"tuya api failed after retries: {last}")


def send(tok, alias, code, value):
    body = json.dumps({"commands": [{"code": code, "value": value}]})
    return api(f"/v1.0/devices/{DEVICES[alias]}/commands", method="POST", body=body, tok=tok)

if __name__ == "__main__":
    tok = get_token()
    cmd = sys.argv[1]
    if cmd == "devices":
        r = api(f"/v1.0/users/{UID}/devices", tok=tok)
        for d in r["result"]:
            print(d["id"], "|", d["name"], "|", d["category"], "| online:", d["online"])
    elif cmd == "ac":
        parent = {"ac_hall": "ir_hall", "ac_room": "ir_room"}[sys.argv[2]]
        body = json.dumps({"code": sys.argv[3], "value": int(sys.argv[4])})
        r = api(f"/v2.0/infrareds/{DEVICES[parent]}/air-conditioners/{DEVICES[sys.argv[2]]}/command", method="POST", body=body, tok=tok)
        print(json.dumps(r))
    elif cmd == "status":
        r = api(f"/v1.0/devices/{DEVICES[sys.argv[2]]}/status", tok=tok)
        print(json.dumps(r["result"], ensure_ascii=False))
    elif cmd in ("on", "off"):
        print(json.dumps(send(tok, sys.argv[2], "switch", cmd == "on")))
    elif cmd == "set":
        print(json.dumps(send(tok, sys.argv[2], sys.argv[3], json.loads(sys.argv[4]))))
    elif cmd == "burst":
        n = int(sys.argv[5]); gap = (int(sys.argv[6]) / 1000.0) if len(sys.argv) > 6 else 0.06
        val = json.loads(sys.argv[4]); r = None
        for i in range(n):
            r = send(tok, sys.argv[2], sys.argv[3], val)
            assert r.get("success"), r
            if i < n - 1: time.sleep(gap)
        print(json.dumps(r))
