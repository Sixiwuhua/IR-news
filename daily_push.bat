@echo off
cd /d "D:\code\IR news"
C:\Users\dingc\AppData\Local\Programs\Python\Python314\python.exe daily_push.py >> data\push_log.txt 2>&1
