@echo off
REM IR News 飞书网关启动脚本
REM 将此脚本放入 Windows 启动文件夹：shell:startup

set FEISHU_APP_ID=cli_aaafc2d6aee2dbfe
set FEISHU_APP_SECRET=NSbCkahig2tfQVWnSyKtDfTJq2bzA2dX

cd /d "D:\code\IR news"
start /B python feishu_gateway\main.py > gateway.log 2>&1
echo IR News Gateway started
