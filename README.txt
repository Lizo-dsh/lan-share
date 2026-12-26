lan-share 一键文件共享
====================

用法
1. 双击「启动文件共享.bat」，窗口会显示监听地址：0.0.0.0:10001
2. 把要分享的文件放进 shared\ 目录
3. 其他机器用浏览器打开 http://<本机IP>:10001/ 或执行 wget http://<本机IP>:10001/文件名
   支持断点续传（Range）
4. 关闭窗口（或 Ctrl+C）即停止服务

其他机器访问不了时
- 以管理员身份运行「放行防火墙_管理员.bat」（会弹 UAC），放行 TCP 10001 入站，来源限定 192.168.2.0/24。
  需要更多网段可达时，把该 bat 里的 remoteip 改成 any 后重新运行。

回滚
- 删除整个 lan-share 目录即可（绿色，无注册表/安装项）
- 删除防火墙规则：netsh advfirewall firewall delete rule name="lan-share-10001"

文件
- server.py  服务端（Python 3，仅标准库）
- 启动文件共享.bat   一键启动
- 放行防火墙_管理员.bat  一次性放行入站
- shared\            共享目录
- access.log         访问日志（运行时生成）
