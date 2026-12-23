# istore-repo
iStore的软件包仓库，存放已编译的ipk/apk文件

# PR指南

## PR HERE
有新插件则 PR 插件源码到这里： https://github.com/istoreos/istoreos-app-hub/tree/main/apps
我会一并帮大家打包为 IPK/APK 并一并提交 meta，提交插件更简单些。

其他问题到论坛：https://www.koolcenter.com

## 原则
为节省仓库体积以及防止恶意软件：
1. 请勿提交 OpenWRT 官方仓库已经存在的包
2. 如果是开源软件请在PR信息中提供仓库地址
3. 如果是非开源软件请在PR信息中提供官方网站链接，并且提供软件包或二进制可执行文件的官方下载链接
4. 所有软件包文件名必须带版本号，并且每次上传都不能重名。以免缓存的版本跟索引的 Hash 值不匹配导致安装失败
5. ipk放在bin/packages下，apk放在bin/apks下，对应架构的子文件夹
6. 如果一个软件同时支持opkg和apk，那么ipk和apk都上传
7. 软件包只收集aarch64和x86_64架构，其中aarch64的ipk是aarch64_cortex-a53架构，apk是aarch64_generic架构

## 流程
1. Fork本仓库，如果已经fork过则打开fork的仓库。
2. 切换到 `main` 分支
3. 同步上游仓库：点击 `Fetch upstream`，再点击 `Fetch and merge` 即可，这一步如有疑问请参考[官方文档](https://docs.github.com/en/github/collaborating-with-pull-requests/working-with-forks/syncing-a-fork#syncing-a-fork-from-the-web-ui) 
4. 创建PR用的临时分支：切换到 `main` 分支，点击分支下拉菜单，在输入框输入新分支的名称（也就是不存在的分支名称），例如 `add_app_jellyfin` ，搜索结果会变成 `Create branch: *** from 'main'` ，点这个搜索结果，稍等会自动创建并切换到新分支
5. 在新分支中进行更改，上传ipk/apk文件。如果是更新一个包，不需要删除老版本文件，只需上传新的文件，合并时会自动清理老版本文件
6. 完成以后提交PR，目标分支选择`pending`
7. 等PR合并以后，可以在 `branches` 页面删除临时分支，也可以保留临时分支，但是不要再用这个临时分支进行变更和PR

注意：`main`分支是保护分支，任何人包括管理员都不能直接提交，必须通过其它分支发起PR来变更
