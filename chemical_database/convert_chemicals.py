import csv
import json
import datetime
import os
import sys

# 设置文件名
INPUT_FILE = 'ChemicalBook.csv'
OUTPUT_FILE = 'common_chemicals_converted.json'

def convert_csv_to_json():
    print(f"正在寻找文件: {INPUT_FILE} ...")
    
    # 检查文件是否存在
    if not os.path.exists(INPUT_FILE):
        print(f"❌ 错误: 在当前目录下找不到 {INPUT_FILE}")
        print("请确认 CSV 文件是否和本脚本在同一个文件夹内。")
        return

    data = {
        "version": "1.0",
        "last_updated": datetime.datetime.now().isoformat(),
        "chemicals": []
    }

    try:
        # 尝试使用 utf-8-sig 读取 (Excel 导出的 CSV 常用)
        # 如果报错，可以尝试将 encoding 改为 'gbk'
        with open(INPUT_FILE, 'r', encoding='utf-8-sig') as csvfile:
            print("正在读取 CSV 文件...")
            reader = csv.DictReader(csvfile)
            
            index = 1
            for row in reader:
                cas = row.get('CAS', '').strip()
                cn_name = row.get('中文名称', '').strip()
                en_name = row.get('英文名称', '').strip()
                mf = row.get('MF', '').strip()
                
                if cas or cn_name:
                    chemical_entry = {
                        "index": index,
                        "cas_number": cas,
                        "chinese_name": cn_name,
                        "english_name": en_name,
                        "mf": mf
                    }
                    data["chemicals"].append(chemical_entry)
                    index += 1

        print(f"读取完毕，正在写入 JSON ({index-1} 条数据)...")
        
        with open(OUTPUT_FILE, 'w', encoding='utf-8') as jsonfile:
            json.dump(data, jsonfile, ensure_ascii=False, indent=2)
            
        print("✅ 转换成功！")
        print(f"文件已保存为: {os.path.abspath(OUTPUT_FILE)}")

    except Exception as e:
        print(f"\n❌ 发生错误: {e}")
        print("提示: 如果是编码错误，请检查 CSV 是否为 UTF-8 格式。")

if __name__ == "__main__":
    convert_csv_to_json()
    print("\n" + "="*30)
    input("按回车键退出...")  # <--- 这行代码防止闪退