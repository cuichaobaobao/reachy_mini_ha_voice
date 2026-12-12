"""Verify the actual vendored wake handler captures direction before any chime."""
import asyncio
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from aioesphomeapi.model import VoiceAssistantEventType

from reachy_mini_ha_voice.direction import DirectionReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'reachy_mini_ha_voice/vendor/lva'))
from linux_voice_assistant.models import DetectionResult
from linux_voice_assistant.peripheral_api import LVAEvent, PeripheralAPIServer
from linux_voice_assistant.pipeline.standard import StandardPipeline
from linux_voice_assistant.pipeline.wake_word_verification import WakeWordVerificationPipeline


async def check_wakeup(listen_during_sound, verify=False):
    order = []
    reader = DirectionReader()
    reader.update({'doa': {'angle': 1.0, 'speech_detected': True},
                   'head_pose': {'yaw': .2}}, time.monotonic())

    def snapshot():
        order.append('direction')
        return reader.snapshot()

    api = PeripheralAPIServer()
    api._loop = asyncio.get_running_loop()
    api.emit_event = AsyncMock()
    state = SimpleNamespace(
        muted=False, wake_direction_reader=SimpleNamespace(snapshot=snapshot),
        tts_player=Mock(), listen_during_wake_sound=listen_during_sound,
        timer_alarm=Mock(), wakeup_sound='wake.flac', peripheral_api=api,
        duck_music=Mock(), alarm_player=Mock(), available_wake_words={},
    )
    api.set_state(state)
    state.tts_player.play.side_effect = lambda *a, **kw: order.append('chime')
    connection = Mock()
    if verify:
        pipeline = WakeWordVerificationPipeline(state, connection, lambda: True)
        pipeline.handle_audio(bytes(640), bytes(640))
    else:
        pipeline = StandardPipeline(state, connection)

    word = SimpleNamespace(wake_word='Okay Nabu')
    detection = DetectionResult('okay_nabu', 0, .95, .8)
    pipeline.wakeup(word, detection)
    pipeline.wakeup(word, detection)
    assert order == (['direction'] if verify else ['direction', 'chime']), order
    event, data = api.emit_event.call_args_list[0].args
    assert event == LVAEvent.WAKE_WORD_DETECTED
    assert data['direction']['angle'] == 1.0
    assert data['direction']['head_yaw'] == .2
    if not verify and not listen_during_sound:
        state.tts_player.play.call_args.kwargs['done_callback']()
    connection.send_messages.assert_called_once()
    request = connection.send_messages.call_args.args[0][0]
    assert request.start and request.audio_settings.volume_multiplier == 1.0
    if verify:
        assert request.wake_word_audio_bytes == request.wake_word_audio_bytes2 == 640
        pipeline.handle_voice_event(VoiceAssistantEventType.VOICE_ASSISTANT_WAKE_WORD_REJECTED, {})
        assert not pipeline.active
        assert api.emit_event.call_args.args[0] == LVAEvent.IDLE


async def main():
    await check_wakeup(False)
    await check_wakeup(True)
    await check_wakeup(False, verify=True)
    print('Wake direction, chime ordering, HA audio and verification rejection passed')


asyncio.run(main())
