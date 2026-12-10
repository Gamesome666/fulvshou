# -*- coding: utf-8 -*-
import subprocess, base64, os, sys

samples = [
    ("gen_zh_1", "我有点头晕怎么办"),
    ("gen_zh_2", "血压高要注意什么"),
    ("gen_zh_3", "晚上睡不着觉"),
    ("gen_zh_4", "心口痛是不是心脏病"),
    ("gen_zh_5", "糖尿病能吃什么水果"),
]
out_dir = os.path.abspath("tmp_asr")
os.makedirs(out_dir, exist_ok=True)

ps_lines = ["Add-Type -AssemblyName System.Speech",
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer"]
for name, text in samples:
    path = os.path.join(out_dir, name + ".wav").replace("\\", "\\\\")
    # 用 base64 传递文本避免编码问题
    tb64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
    ps_lines.append(f"$txt=[System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('{tb64}'))")
    ps_lines.append(f"$s.SetOutputToWaveFile('{path}')")
    ps_lines.append("$s.Speak($txt)")
    ps_lines.append("$s.SetOutputToNull()")
    ps_lines.append(f"Write-Output ('ok {name}')")
ps_lines.append("$s.Dispose()")
script = "\r\n".join(ps_lines)
enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
r = subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", enc], capture_output=True, text=True)
print("STDOUT:", r.stdout)
print("STDERR:", r.stderr[-500:] if r.stderr else "")