---
title: 逐行拆一个反向 SSH 隧道的 systemd 单元
comments: true
typora-root-url: ..
date: 2026/11/24 17:21:19
updated: 2026/11/24 17:21:19
tags:
  - systemd
  - ssh
  - Linux
categories:
  - 运维
---

# 逐行拆一个反向 SSH 隧道的 systemd 单元

内网那台机器没有公网入口，SSH 只能由它自己连出去。文件放在 `/etc/systemd/system`：

```
[root@localhost system]# pwd
/etc/systemd/system
[root@localhost system]# cat reverse-ssh.service
```

全文如下。先贴一份带注释的完整版本，再按段拆开说。

```ini
# /etc/systemd/system/reverse-ssh.service
# 内网机器主动连出去，在远端开 4021，把连接转回本机 22

[Unit]
# systemctl status / list-units 里显示的一行说明
Description=Reverse SSH tunnel to 203.0.113.10 (0.0.0.0:4021 -> local 22)
# 只排顺序：等网络就绪再启动，本身不会拉起这个 target
After=network-online.target
# 弱依赖：把 network-online.target 一并拉起
Wants=network-online.target
# 0 = 关闭启动频率限制；systemd 230 起这个选项在 [Unit] 段才生效
StartLimitIntervalSec=0

[Service]
# ssh -N 一直挂前台，systemd 直接盯这个进程；加了 -f 转后台就会误判为退出
Type=simple
# -N 只做转发不执行命令；-T 不申请伪终端
# ServerAliveInterval=15 / ServerAliveCountMax=3：45 秒无响应就退出，交给 systemd 重连
# ExitOnForwardFailure=yes：转发建不起来立刻退出，避免"进程活着但隧道不通"
# BatchMode=yes：不交互，缺密码或私钥口令时直接失败而不是卡住
# StrictHostKeyChecking=no + UserKnownHostsFile=/dev/null：不校验、不记录对端指纹
# -i /root/.ssh/id_rsa：system 级单元以 root 运行，私钥在 /root 下可读
# -R 0.0.0.0:4021:127.0.0.1:22：远端监听 4021 转发到本机 22，远端需 GatewayPorts
# deploy@203.0.113.10：远端账号，只需能登录并允许 TCP 转发
ExecStart=/usr/bin/ssh -N -T \
  -o ServerAliveInterval=15 \
  -o ServerAliveCountMax=3 \
  -o TCPKeepAlive=yes \
  -o ExitOnForwardFailure=yes \
  -o BatchMode=yes \
  -o StrictHostKeyChecking=no \
  -o UserKnownHostsFile=/dev/null \
  -i /root/.ssh/id_rsa \
  -R 0.0.0.0:4021:127.0.0.1:22 \
  deploy@203.0.113.10
# 无论退出码是什么都重启，正常退出 0 也重启
Restart=always
# 两次重启之间等 10 秒，别把日志打满
RestartSec=10

[Install]
# systemctl enable 在 multi-user.target.wants 下建软链接，开机自启
WantedBy=multi-user.target
```

systemd 的注释只能独占一行，`#` 写在指令后面会被当成值的一部分，所以注释都放在被解释的指令前面。`ExecStart` 的续行中间同样不能插注释——续行会被拼成同一条指令，夹在里面的 `#` 也会变成参数。

下面按段拆。

```ini
[Unit]
Description=Reverse SSH tunnel to 203.0.113.10 (0.0.0.0:4021 -> local 22)
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0
```

`Description` 只是给 `systemctl status` 和 `systemctl list-units` 显示的一行说明，写清两端端口，以后 `journalctl` 里翻日志不用再回去看文件。

`After=network-online.target` 管的是先后顺序：等网络"在线"之后再启动这个单元。它本身不会把 `network-online.target` 拉起来，所以下面还要一行 `Wants=network-online.target`——这是弱依赖，被依赖的 target 会被一起启动，但它失败也不会连带本单元失败。只有 `After` 没有 `Wants` 时，如果开机时没人拉起 `network-online.target`，这个 `After` 形同虚设，ssh 会在网卡还没拿到地址时就跑起来，然后连不上。

`StartLimitIntervalSec=0` 关掉了 systemd 的启动频率限制。[Unit] 段里写这个位置是对的，`StartLimitIntervalSec` / `StartLimitBurst` 从 systemd 230 起就搬到了 `[Unit]`，老版本教程里写在 `[Service]` 下面的写法在新系统上会被忽略。置 0 之后，配合后面的 `Restart=always`，进程退多少次都会被重新拉起，永远不会停在 `failed` 状态。好处是网络抖动、对端重启都能自己恢复；代价是私钥权限错了、对端拒绝登录这种确定性故障，也会每 10 秒重试一次，`systemctl status` 只能看到 `activating (auto-restart)`，得去翻 `journalctl -u reverse-ssh` 才能看到真正的原因。

```ini
[Service]
Type=simple
ExecStart=/usr/bin/ssh -N -T \
  -o ServerAliveInterval=15 \
  -o ServerAliveCountMax=3 \
  -o TCPKeepAlive=yes \
  -o ExitOnForwardFailure=yes \
  -o BatchMode=yes \
  -o StrictHostKeyChecking=no \
  -o UserKnownHostsFile=/dev/null \
  -i /root/.ssh/id_rsa \
  -R 0.0.0.0:4021:127.0.0.1:22 \
  deploy@203.0.113.10
Restart=always
RestartSec=10
```

`Type=simple` 配 `-N`：`-N` 告诉 ssh 不执行远程命令、只做端口转发，进程会一直挂在前台，systemd 把它当作主进程盯着。这里千万别加 `-f` 让它转后台，那样 ssh 会 fork 出去、父进程立刻退出，`Type=simple` 会认为服务启动完就结束了，接着 `Restart=always` 开始连环重启。

`ExecStart` 里的反斜杠是 systemd 自己的续行语法，不是 shell 的。续行处会被替换成一个空格再拼接，所以参数之间不会粘连。反过来，这里也没有 shell，`~` 不会展开、`$VAR` 不会替换、引号里的通配也不生效，路径只能老老实实写全。`/usr/bin/ssh` 写绝对路径就是为了不依赖 systemd 自己那套可执行文件搜索路径。

几个 `-o` 参数：

- `-N` 只建隧道，不执行命令。
- `-T` 不申请伪终端。systemd 下没有终端，不加这个虽然一般也能连，但有些配置里 ssh 会因为拿不到 tty 报错。
- `ServerAliveInterval=15` 每 15 秒往对端发一次 keepalive。
- `ServerAliveCountMax=3` 连着 3 次没有回应才断开，也就是大约 45 秒。默认值就是 3，写出来是为了让这套行为留在文件里。两者合起来解决的是"链路已经死了但 TCP 还挂着"的情况：NAT 表项过期、对端机器网络断了，ssh 自己不知道，加了这个才会主动退出，让 systemd 去重启。
- `TCPKeepAlive=yes` 是 TCP 层的保活，默认就是 yes，写在这里等于显式确认。
- `ExitOnForwardFailure=yes` 是这几行里最不能省的。不加的话，远端 4021 已经被占用、或者 sshd 不允许绑这个地址，远程转发建不起来，但 ssh 进程照样在跑。systemd 看到主进程活着就不会重启，服务显示 `active (running)`，从外面却连不进来，只能靠人发现。加上之后转发一失败 ssh 立刻退出，`Restart=always` 就会接管。
- `BatchMode=yes` 禁止一切交互输入。systemd 启动的进程没有可用的 stdin，真需要输密码或私钥口令时会卡在那里等，直到超时被当成失败；`BatchMode` 让它直接报错退出，错误原因能立刻进日志。
- `StrictHostKeyChecking=no` 加上 `UserKnownHostsFile=/dev/null`，等于每次连接都不校验对端主机指纹、也不往 known_hosts 里写东西。好处是不会因为换机器、重装系统卡在 `Host key verification failed`，也不用担心 root 的 `known_hosts` 被写脏；代价是放弃了对端身份校验，这条链路上出现中间人时 ssh 不会报警。

`-i /root/.ssh/id_rsa` 是登录用的私钥。这个单元是 system 级单元，没有写 `User=`，所以以 root 身份运行，读 `/root` 下面的文件没问题。如果哪天改成 `User=xxx`，私钥路径和权限都得跟着换，而且 `StrictModes` 会检查 `~/.ssh` 和私钥的属主与权限。

`-R 0.0.0.0:4021:127.0.0.1:22` 是整个服务的核心：在远端 `203.0.113.10` 上监听 `0.0.0.0:4021`，收到的连接转到本机的 `127.0.0.1:22`。这里有个容易只做对一半的地方——客户端写 `0.0.0.0` 只是"申请"绑所有地址，真正能不能绑由远端 sshd 决定。远端的 `sshd_config` 里 `GatewayPorts` 默认是 `no`，此时 sshd 会拒绝绑非回环地址，远程转发直接失败；要么在远端改成 `GatewayPorts clientspecified`（只尊重客户端指定的地址）或 `yes`，要么就只能接受 `127.0.0.1:4021`、从远端本机再跳一层。因为上面有 `ExitOnForwardFailure=yes`，这种失败会以 `remote port forwarding failed for listen port 4021` 出现在日志里，而不是静默地"看起来在跑"。

`deploy@203.0.113.10` 是远端账号。`deploy` 只需要能登录、能建这条转发，不需要 sudo，也不需要 shell 之外的权限；对端如果限制了 `AllowTcpForwarding no` 或 `PermitOpen`，同样会在这一步失败。

`Restart=always` 表示无论退出码是什么、哪怕是正常退出 0，都重启。`RestartSec=10` 是两次重启之间等 10 秒，避免对端拒绝连接时把日志和 CPU 打满。这两行加上前面关掉的启动频率限制，就是"只要能连就一直连"的策略。

```ini
[Install]
WantedBy=multi-user.target
```

`WantedBy=multi-user.target` 决定 `systemctl enable` 时在哪建软链接。写成这样，`enable` 会在 `/etc/systemd/system/multi-user.target.wants/` 下生成指向 `reverse-ssh.service` 的链接，开机进入多用户模式时被拉起。只把文件丢进 `/etc/systemd/system` 是不会自启的，必须 `enable`。

改完文件后的操作：

```bash
systemctl daemon-reload
systemctl enable --now reverse-ssh
systemctl status reverse-ssh
```

`daemon-reload` 不能省，否则 systemd 用的还是内存里那份旧的单元定义。`status` 里看到的是：

```
Active: active (running) since Mon 2026-11-24 17:21:19 CST; 3s ago
Main PID: 1832 (ssh)
```

主进程名是 `ssh`，说明 `-N` 起效、ssh 没有 fork。要确认隧道真的通了，在远端机器上看监听地址：

```bash
ss -lntp | grep 4021
```

```
LISTEN 0  128  0.0.0.0:4021  0.0.0.0:*  users:(("sshd",pid=1121,fd=10))
```

左边是 `0.0.0.0:4021` 才说明 `GatewayPorts` 那边配对了；如果显示 `127.0.0.1:4021`，从外网连不进来。真要盯重连，用 `journalctl -u reverse-ssh -f`，每次断开重连都会留下 `Connection reset by peer`、`Timeout, server 203.0.113.10 not responding` 之类的记录，跟着后面 10 秒的重启。
