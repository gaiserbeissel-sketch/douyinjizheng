import json
import os

# Chrome Local State 文件路径
local_state_path = os.path.expanduser(r"~\AppData\Local\Google\Chrome\User Data\Local State")

if os.path.exists(local_state_path):
    with open(local_state_path, 'r', encoding='utf-8') as f:
        local_state = json.load(f)
    
    # 获取 Profile 信息
    profiles = local_state.get('profile', {}).get('info_cache', {})
    
    print("Chrome Profile 名称映射:")
    print("=" * 50)
    for profile_id, info in profiles.items():
        name = info.get('name', 'Unknown')
        print(f"Profile ID: {profile_id}")
        print(f"  名称: {name}")
        print()
else:
    print("Local State 文件不存在")
