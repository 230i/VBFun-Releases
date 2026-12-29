# VBFun · 轻松逛B站

Android 15 及以上可用的第三方哔哩哔哩客户端。支持手机和平板，针对 OriginOS 做了界面适配。与哔哩哔哩、vivo 均无隶属关系。

**[下载最新版](https://github.com/230i/VBFun-Releases/releases/latest)**　·　[全部版本](https://github.com/230i/VBFun-Releases/releases)　·　[反馈问题](https://github.com/230i/VBFun-Releases/issues)

在发布页展开 **Assets**，选择以 `.apk` 结尾的文件。无需下载源码或更新清单。同签名的 0.17 至 0.21 可直接覆盖安装 0.22。0.16 和新版可以共存。

## 0.22 的变化

- **关闭小窗后保留播放位置**　在桌面关闭系统画中画，暂停视频。回到原任务时可手动继续，若已在应用中浏览其他页面则保留该页。恢复记录只保存在当前进程内。
- **改善首页推荐**　区分手机与平板请求，修复翻页位置停滞和不同来源混用缓存。推荐由 B 站提供，内容和排序可能与官方客户端不同。
- **检查更新**　启动时默认每天检查一次。在「设置 → 关于 → 版本详情」可手动检查或关闭自动检查。收到提示后可以下载、下次再提醒、改为手动更新或忽略该版本。下载后核对文件和签名，由你确认安装。更新成功后自动清理应用内下载的安装包。

## 试用建议

可以试试手势切换播放、离线缓存、AI 总结与可调节的玻璃材质。在桌面组件列表添加「VBFun 启动图标」，拖动边框可切换常用尺寸。它与手机系统的图标变形功能分开工作。

反馈时请提供版本、设备型号、系统版本和复现步骤。发图前请遮住账号、私信和二维码。请勿公开登录凭据或完整网络日志。

## 安装包与对应源码

- 包名为 `com.vbfun.android.next`。发布证书 SHA-256 为 `a3fe6bbab02e90ad7af892f66fee827bdd20042fa1994cc84d5e1eae6f521434`。
- [0.22 安装包](https://github.com/230i/VBFun-Releases/releases/download/v0.22/VBFun-0.22.apk)　·　[0.22 完整源码](https://github.com/230i/VBFun-Releases/releases/download/v0.22/VBFun-0.22-source.zip)　·　[SHA-256 校验清单](https://github.com/230i/VBFun-Releases/releases/download/v0.22/VBFun-0.22-SHA256.txt)
- 每版的完整对应源码在该版附件 `VBFun-版本号-source.zip`，包含构建说明、第三方声明和许可证。GitHub 自动生成的 Source code 压缩包仅包含本发布仓库的说明和许可证。
- 基于 [bdFun](https://github.com/QxTeak/bdFun) 与 [HyperBili](https://github.com/macisi/hyper-bdfun) 等项目修改，感谢上游开发者。项目遵循 [GPL v3](LICENSE)，第三方内容的许可见源码中的 THIRD_PARTY_NOTICES.md。
