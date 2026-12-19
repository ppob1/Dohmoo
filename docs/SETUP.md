# 配置与故障排查

[返回首页](../README.md) · [操作口令](../app/使用说明.txt)

## 从零启动

1. 在 Windows x64 安装常规版 Python 3.13 x64，保留 pip、venv 和 py 启动器。无需管理员权限。源码包与发行包都从根目录的 Start.cmd 启动。
2. 首次启动在本地建立 .venv。提示出现后按回车，用 pip 安装 requirements.txt。Playwright 复用本机 Edge 或 Chrome，无需安装一套额外浏览器。程序从 Controls.cs 编译控件桥，依赖 Windows 的 .NET Framework 4.x 和 WPF。
3. 双击 Check.cmd 查看组件状态。它只检查本地文件和本机模型服务，未检测到的可选组件不妨碍基础文字操作。
4. 点击悬浮条或按 Ctrl + Alt + J。想知道有没有收音，请先在设置中看音量条和识别文本。开麦用 Ctrl + Alt + 空格。

## 开启本地语音

双击 **Voice.cmd**，按提示选择是否从 [sherpa-onnx 的发布页](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) 获取下列两个文件。也可事先把这两个文件放在 Start.cmd 旁离线导入。脚本会验证 SHA-256，只提取模型与词表。已有不同版本的文件不会被覆盖。

- sherpa-onnx-paraformer-zh-small-2024-03-09.tar.bz2
- silero_vad.onnx

如已有解压好的模型，设置 voice 指向包含 silero_vad.onnx 和 sherpa-onnx-paraformer-zh-small-2024-03-09 子目录的文件夹，后者含 model.int8.onnx、tokens.txt。重启哆沐，在设置中选麦克风和系统中文音色，先用「插话测试」。如需限定本人声音，使用自己录入的样本。多人同说时仍可能误识别。

默认使用 Windows 中文系统语音。可选 Kokoro ONNX 音色需要 voice 下的 kokoro-int8-multi-lang-v1_1 完整目录。另两种中文音色由独立 CPU 进程加载，tts_python 指向已有 Python，tts_packages 指向含 torch、jieba、kokoro 的包目录，tts_model 指向 Kokoro-82M-v1.1-zh 及 voices 目录。请自行核对模型许可和使用条件。

## 接入自己的本地模型

将根目录 local.example.json 复制为 **local.json**，按需改动。相对路径以 Start.cmd 所在目录为准，Windows 路径建议使用正斜杠。只填本机路径，不要填密码。修改后退出并重启。

- 使用原生 Basalt 时保留 api 为 basalt，默认端口 8082。先启动服务，GET /health 需报告 service 为 basalt、loaded 为真、loading 为假，model 与配置一致。
- 其他提供 OpenAI 兼容接口的**本机**服务可使用下面的完整示例。先把 model 改为 GET /v1/models 返回的实际 id。文字对话需要 POST /v1/chat/completions，看图还需要 image_url 和内嵌 PNG 支持。只连接 127.0.0.1，不支持要求密钥的端点。兼容模式是实验功能，未覆盖各家服务。

```json
{
  "api": "openai",
  "port": 8080,
  "model": "replace-with-local-model-id",
  "voice": "models"
}
```

使用 Check.cmd 检查连通性，再找一个无隐私的窗口试「总结当前窗口」。始终使用可信的本机推理端点，检查它是否有云端转发或保存日志。性能浮条的 TPS 和 prefill 来自 basalt_log 指定的实际运行日志。没有对应日志时不估算。GPU 利用率需要 NVML。

## 软件与工作项目

| 配置键 | 用法 |
|---|---|
| browser | 可选，填 chrome.exe 或 msedge.exe 完整路径 |
| blender | blender.exe 的完整路径。自动查找 PATH 和标准安装目录。部分审查和预览依赖可选的 blender-expert 脚本 |
| dsh_runtime / dsh_python | 已有匹配的 DSH 运行目录、运行控制器用的 Python。默认关闭 DSH 参考 |
| dsh_home / dsh_workspace | 会话与 skills 所在的主目录、授权工作目录。skill_labels 可选，用键值对给技能起中文别名 |
| gem_url | 本人有权使用且与适配器兼容的 HTTPS 游戏地址。默认留空 |

DSH 是特定版本的扩展。原适配器使用 desktop-qwen/controller.py、0.2.2-rc.2、Node 24.22.2 和本机 3081 网页服务，保留了启动器、控制器和工具配置校验。仅有通用 DSH 安装可能无法连接。校验不匹配时保留本机模式，请勿绕过。普通语音参考只读上下文。明确委派的独立任务可能在 DSH 留档。

随包的 app/自主项目/输入/支架备料 提供模拟库存和装配图。三套的正确缺口是 160×96×8 底板 3 件、直径 12 高 68 的圆柱 7 件、12×80×10 长方体 2 件。可用这个答案检查生成表格。输出在 app/自主项目/交付。将单套构件.csv 在 Excel 中打开并选 A1:G9，可练习零件表建模。仅供概念验证，请人工核对尺寸和公差。

坦克实验限定桌面上的「坦克大战.html」且内容哈希与 app/tankdesk.py 相符。同名其他游戏不会通过校验。没有该文件可用网页游戏训练试验视觉探索。请遵守站点规则，勿用于在线竞技。

## 排障与更新

- 找不到 Python 时检查 py -3.13 或 python 命令。依赖安装失败时核对网络、Python 版本和可用的二进制包。没有离线包时不可完全断网首次安装。
- 如果控件桥构建失败，查看 .NET Framework 4.x 编译器和 WPF 组件。窗口没反应时检查是否已有哆沐在托盘运行，或是否正在操作提权窗口。
- 没有声音先检查系统中文语音、默认输入设备、麦克风权限和模型目录。回声重时先降低外放音量或改用耳机。
- 更新时退出旧版，解压到新目录，按需复制自己核对过的 local.json。不要把整个运行目录发给别人。旧目录留作回退，删除前单独备份自己要保留的输出。
- 开发者可在已有依赖的环境中运行 `python -B tools/smoke.py --offline`。检查不打开麦克风，不控制实际桌面。
