# 拾光 · 本地照片分类

## Windows 桌面版 3.2.0

拾光在本地建立照片索引，按拍摄时间浏览、搜索和整理照片。通过本机 Ollama 识别图片和解析检索条件。模型权重需另行准备，浏览图库无需下载模型。

- 智能分类使用旧版九类规则。确认后按「来源 / 标签 / 照片」归档，默认移动原图，确认前可切换为复制。相似照片可离线按配色与构图查找。
- 便携版 Shiguang-Portable-3.2.0-x64.zip 请完整解压并运行 Shiguang.exe。保留 portable.flag 和 userdata。
- 安装版 Shiguang-Studio-3.2.0.msi 可直接安装，支持自定义位置。免安装 ZIP 和 MSI 均未签名。
- 「仅识别」更新 AI 描述与标签。「智能整理」在确认后可能移动原图，请先用副本试用。详见[使用说明](桌面版.md)。
- [开发计划](PLAN.md) · [验证记录](docs/3.2.md)

### 从源码构建

Windows x64，Python 3.12。执行以下 PowerShell 命令。识别前请在模型管理中配置本机 Ollama。

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe desktop.py
.\build.ps1
.\.venv\Scripts\python.exe tests\verify_package.py
~~~

产物在 dist 下。发布仅分享干净的 ZIP、MSI 和摘要文件，勿分享使用后的便携目录。第三方组件说明见 licenses。项目代码尚未指定开源许可证。

## 3.2.0 最终修复版

- 手动重新打开快速上手时逐步显示三项，不再因配置完成立即消失。
- 默认移动（剪切），归档预览展示原路径和目标路径，区分移动、复制与重复跳过。
- 本地推理不依赖代理变量。联网下载由 Ollama 处理；若代理 Fake-IP 或非公网 DNS 导致重定向拒绝，应保留安全校验并修正下载域名的 DNS，不能保证所有网络均可在线下载。
- 已验证 77 项单元测试与 8 组界面回归；实机验证引导重开、剪切/复制/重复跳过和现有模型识图。
- 新模型在线下载实测受当前网络 DNS 限制，尚未完成。程序与便携包未签名。
- Windows 实机安装、254 个安装文件哈希校验、隔离启动自检及卸载均通过。无需单独安装 Python 或 Qt；智能识图需安装 Ollama 及视觉模型。

## 贡献者与致谢

- [playinginzzz](https://github.com/playinginzzz)：项目发起人、产品设计与决策、使用反馈。
- OpenAI Codex：代码开发、修复、自动化测试与构建。
- 大米（ChatGPT AI 助手）：产品体验评估、实机交互测试、协调开发、版本验收与发布。
- Google Gemini：参与交互体验设计和测试方案讨论。
