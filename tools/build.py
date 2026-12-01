# -*- coding: utf-8 -*-
"""打包 exe：先把 dist/data 挪开，打完再放回来。

PyInstaller 会重建 dist 目录，而用户的记录就存在 dist/data 里，
所以打包前必须先备份——否则一次打包等于把数据删了。
打包中途失败也要把数据放回去，不能让一次失败的构建把库弄没。
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DIST = os.path.join(APP, "dist")
DATA = os.path.join(DIST, "data")
BAK = os.path.join(ROOT, ".build_data_bak")


def main():
    if os.path.isdir(BAK):
        shutil.rmtree(BAK)
    if os.path.isdir(DATA):
        shutil.copytree(DATA, BAK)
        print("· 先备份数据：%s" % DATA)

    rc = 0
    try:
        subprocess.check_call(
            [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "WebMark.spec"],
            cwd=APP)
    except subprocess.CalledProcessError as e:
        rc = e.returncode
        print("· 打包失败（exit %s），先把数据放回去" % rc)
    finally:
        if os.path.isdir(BAK):
            os.makedirs(DIST, exist_ok=True)
            shutil.copytree(BAK, DATA, dirs_exist_ok=True)
            shutil.rmtree(BAK)
            print("· 数据已还原：%s" % DATA)

    if rc:
        return rc

    exe = os.path.join(DIST, "WebMark.exe")
    print("· 完成：%s（%.1f MB）" % (exe, os.path.getsize(exe) / 1048576.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
