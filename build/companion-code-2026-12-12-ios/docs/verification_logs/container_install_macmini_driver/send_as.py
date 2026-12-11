"""이 사용자로, 이 역할이라고 하고, 메시지 하나를 내 본다. 허브가 거절한 것과 돌아온 것을 한 줄로 적는다.

    python send_as.py SOCKET ROLE TOPIC JSON
"""
import json
import sys
import time

from companion.bus import SocketBus

path, role, topic, payload = sys.argv[1], sys.argv[2], sys.argv[3], json.loads(sys.argv[4])
bus = SocketBus(path, role)
heard = []
for pattern in ("hub.cmd", "judge.event"):
    bus.subscribe(pattern, lambda t, p: heard.append((t, p)))
if not bus.wait_connected(3.0):
    print(f"{role}: the hub does not give this role to this user (not connected) {bus.errors}")
    bus.close()
    sys.exit(0)
time.sleep(0.3)
sent = bus.publish(topic, payload)
time.sleep(1.5)
refused = [e.get("code") for e in bus.errors]
print(f"{role} -> {topic} {json.dumps(payload)}: sent={sent} refused={refused} heard={heard}")
bus.close()
