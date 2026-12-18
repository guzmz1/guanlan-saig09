"""Windows launcher. Hold one file lock per installation, before importing the app."""
import json
import msvcrt
import os
from pathlib import Path
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / '程序'))
host = '127.0.0.1'
port_file = root / '程序' / '.guanlan-port'
default_port = int(os.environ.get('GL_PORT', '18039'))


def show_page(port):
    url = f'http://{host}:{port}'
    if os.environ.get('GL_NO_BROWSER'):
        return True
    http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(120):
        try:
            with http.open(url + '/status', timeout=1) as response:
                state = json.load(response)
            if 'ready' in state and 'device' in state:
                if not webbrowser.open(url):
                    print('请在浏览器打开 ' + url, flush=True)
                return True
        except (OSError, ValueError):
            pass
        time.sleep(0.5)
    print('服务尚未就绪，请查看首次启动的窗口。', flush=True)
    return False


def reopen():
    print('本目录的观澜已经启动，正在打开浏览器。', flush=True)
    for _ in range(100):
        try:
            port = int(port_file.read_text(encoding='ascii').strip())
            print(f'http://{host}:{port}', flush=True)
            return 0 if show_page(port) else 1
        except (ValueError, OSError):
            time.sleep(0.1)
    print('请检查首次启动的窗口。')
    return 1


def main():
    with port_file.open('a+b') as info:
        # Lock beyond the digits so a second launcher can read the chosen port.
        info.seek(16)
        try:
            msvcrt.locking(info.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return reopen()
        info.truncate(0)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            for port in range(default_port, min(default_port + 32, 65536)):
                try:
                    server.bind((host, port))
                    break
                except OSError as exc:
                    if exc.winerror not in (10048, 10013):
                        raise
            else:
                print('没有可用的本地端口。请关闭其他观澜窗口后重试。')
                return 1
            info.seek(0)
            info.write(str(port).encode('ascii'))
            info.flush()
            if port != default_port:
                print(f'默认端口 {default_port} 正在使用，本窗口已自动切换端口。')
            print(f'观澜  |  本机离线检索     http://{host}:{port}\n'
                  '正在启动，将自动打开浏览器。请保留此窗口，等页面显示“本地模型就绪”后再检索。\n'
                  '演示结束后在此窗口按 Ctrl+C 退出。', flush=True)
            import uvicorn
            from app import app
            config = uvicorn.Config(app, host=host, port=port, access_log=False, log_level='warning')
            if not os.environ.get('GL_NO_BROWSER'):
                threading.Thread(target=show_page, args=(port,), daemon=True).start()
            try:
                uvicorn.Server(config).run(sockets=[server])
            except KeyboardInterrupt:
                pass
            return 0


if __name__ == '__main__':
    sys.exit(main())
