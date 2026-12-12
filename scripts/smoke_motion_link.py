"""Real SDK WebSocket heartbeat loss and socket reconnection; no robot."""
import threading
import time
from types import SimpleNamespace

import numpy as np
from reachy_mini.io.protocol import HeadPoseMsg, JointPositionsMsg, SetSpeechOffsetsCmd
from reachy_mini.io.ws_client import WSClient
from websockets.exceptions import ConnectionClosed
from websockets.sync.server import serve

from reachy_mini_ha_voice.motion_link import MotionLink

silent = threading.Event()
sockets = []
reconnected_command = threading.Event()
head = HeadPoseMsg(head_pose=np.eye(4).tolist()).model_dump_json()
joints = JointPositionsMsg(head_joint_positions=[0.] * 7, antennas_joint_positions=[0., 0.]).model_dump_json()


def handler(ws):
    sockets.append(ws)
    try:
        while True:
            if not silent.is_set():
                ws.send(head)
                ws.send(joints)
            try:
                ws.recv(timeout=.02)
                if ws is not sockets[0]:
                    reconnected_command.set()
            except TimeoutError:
                pass
    except ConnectionClosed:
        pass


with serve(handler, '127.0.0.1', 0) as server:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = WSClient(host='127.0.0.1', port=server.socket.getsockname()[1])
    client.wait_for_connection()
    robot = SimpleNamespace(client=client)
    robot.set_target = lambda **kw: robot.client.send_command(SetSpeechOffsetsCmd(offsets=[0.] * 6))
    link = MotionLink(robot)

    def drive(seconds):
        end = time.monotonic() + seconds
        outcomes = []
        while time.monotonic() < end:
            outcomes.append(link.send())
            time.sleep(1 / 60)
        return outcomes

    try:
        assert all(drive(.2))
        silent.set()
        assert not all(drive(3)), 'Expected real SDK heartbeat timeout'
        silent.clear()
        assert any(drive(3)), 'SDK did not recover from transient telemetry pause'
        assert len(sockets) == 1, 'Transient heartbeat failure should not replace the connection'
        sockets[0].close(code=1011, reason='injected transport failure')
        drive(9)
        # SDK 1.16+ can reopen the socket inside the existing WSClient.
        assert len(sockets) >= 2, 'No replacement WebSocket connection'
        assert reconnected_command.is_set() and link.send(), 'Commands did not resume on the new socket'
        print('Real SDK heartbeat loss recovered without exit; closed socket reconnected; commands resumed')
    finally:
        link.close()
        robot.client.disconnect()
        server.shutdown()
        thread.join(2)
