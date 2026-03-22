import os
import json
import shutil
import sqlite3
import time

# 读取 Local State 获取 Profile 名称
local_state = os.path.expanduser(r'~\AppData\Local\Google\Chrome\User Data\Local State')
with open(local_state, 'r', encoding='utf-8') as f:
    state = json.load(f)

info_cache = state.get('profile', {}).get('info_cache', {})
print('Profile 名称映射:')
for k, v in info_cache.items():
    print(f'  {k} -> {v.get("name", k)}')

# 检查每个 Profile 的 Cookie
chrome_base = os.path.expanduser(r'~\AppData\Local\Google\Chrome\User Data')

print()
for folder, info in info_cache.items():
    profile_path = os.path.join(chrome_base, folder)
    cookie_paths = [
        os.path.join(profile_path, 'Network', 'Cookies'),
        os.path.join(profile_path, 'Cookies'),
    ]
    
    for cookie_path in cookie_paths:
        if os.path.exists(cookie_path):
            print(f'{folder} ({info.get("name", folder)}): Cookie存在')
            try:
                temp_db = f'temp_{int(time.time())}.db'
                shutil.copy2(cookie_path, temp_db)
                conn = sqlite3.connect(temp_db)
                cursor = conn.cursor()
                # 先查看所有抖音相关的host
                cursor.execute("SELECT DISTINCT host_key FROM cookies WHERE host_key LIKE '%douyin%' OR host_key LIKE '%bytedance%'")
                cookies = cursor.fetchall()
                print(f'  抖音相关Cookie数量: {len(cookies)}')
                for c in cookies[:10]:
                    print(f'    - {c[0]}')
                conn.close()
                os.remove(temp_db)
            except Exception as e:
                print(f'  读取失败: {e}')
            break
        else:
            print(f'{folder}: Cookie不存在')
