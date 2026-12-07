# Bundle Origin Atlas · 发布包译文溯源

[English](README.md) · [浏览器实录](https://master-626.github.io/bundle-origin-atlas/watch.html) · [发行下载](https://github.com/Master-626/bundle-origin-atlas/releases/latest)

![实机工作台](docs/media/cover.png)

**屏幕上的字没变，提供它的文件可能已经变了。** 给两个实际发行的 JAR、一组必须交付的键、用户语言和部署机器的默认语言，本地工作台会列出每种组合命中了哪个资源，以及每个键最终来自哪里。无需把 JAR 放进 classpath。

### 五分钟复验

在 Release 下载 wheel 和 SHA256SUMS，用 PowerShell 的 `Get-FileHash` 或系统 `sha256sum` 对照摘要。Python 3.11 及以上，在独立虚拟环境中运行：

```sh
python -m pip install --no-index --no-deps ./bundle_origin_atlas-0.1.0-py3-none-any.whl
bundle-atlas -w atlas-data demo
bundle-atlas -w atlas-data serve --port 8767
```

打开 http://127.0.0.1:8767/ 。在 fr-CA 路线上选取 `same.caption`，核对文本相同、来源层级却变化的证据；切换 en-US 与主机 fr 观察主机回落，再调查中文包文件的大小写。接受已知风险必须留下原因；可撤回决定、导出该版本状态，修正后用新包另开审核。

### 命令行交接

```sh
bundle-atlas fixtures harbor-inputs
bundle-atlas -w atlas-data audit harbor-inputs/old.jar harbor-inputs/new.jar harbor-inputs/contract.json
bundle-atlas -w atlas-data show --request fr-CA --host root --key same.caption
bundle-atlas -w atlas-data gate
bundle-atlas -w atlas-data audit harbor-inputs/old.jar harbor-inputs/corrected.jar harbor-inputs/contract.json
bundle-atlas -w atlas-data gate
```

首次门禁返回 3（未处置）；修正样例返回 0，旧记录不变；无效输入返回 2。`audit` 成功创建审核时返回 0，即使门禁尚未通过；CI 中应另外运行 `gate`。用 `--help` 查询导出、复核和恢复指令。运行时仅用 Python 标准库。独立的 JDK 验证通过 3 个请求语言 × 2 个主机语言 × 7 个键 × 2 个发行物，共 84 组来源和值的对照。CLI 与浏览器共享同一工作区。不要将工作区提交到版本库或对外网开放。

### 按主机语言筛选

新增 `show --host LOCALE`，按主机默认语言精确筛选发现，可与 `--request`、`--key` 和 `--audit-id` 联用。仅顶层 `findings` 列表受到筛选，完整报告、门禁统计和确认记录均保持原样。没有匹配时返回空列表和退出码 0；打包警告不属于具体主机，因此不会出现在此筛选结果中。请使用不带筛选的 `show` 和 `gate` 判断完整发布状态。

### 开发与验证

在源码目录创建并激活虚拟环境后，运行：

```sh
python -m pip install --require-hashes -r requirements-build.lock
python -m pip install ruff==0.11.13 pytest==8.4.2
python -m build --wheel --no-isolation
python -m pip install --no-index --no-deps --force-reinstall --find-links dist bundle-origin-atlas==0.1.0
python -m ruff check .
python -m pytest
python -m unittest discover -s tests -v
```

本项目采用 `src/` 布局，测试前必须安装 wheel；修改包代码后需重新构建和安装。安装工具需要网络或本地 wheel 缓存，测试本身离线运行，HTTP 测试只访问本机回环地址。发布源码打包测试在 Git 可用时运行，否则明确跳过。有 `java`、`javac` 的 JDK 环境再运行 `python examples/verify_handoff.py`。CI 保留 Linux/Windows、JDK 对照及 Linux Chromium 流程，增加 Ruff 和 pytest，并逐步检查每个命令的退出状态。

工具关注“打包之后究竟查到了哪个文件”，不是译文编辑器或 Maven 缺键统计器。仅覆盖声明的 properties 类路径子集；不能替代真实应用的模块、类资源或定制 Control。详见[架构、限制与重建](docs/architecture.md)、[隐私边界](SECURITY.md)。MIT 许可；开发使用 AI 辅助，图像与视频来自运行中的真实界面。
