"""IT 本地核验。仅接收活动后台直接导出的原始核验表，勿先另存。仅在内部授权设备运行。"""
import csv
import os
import re
import sys
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile

def rows(path):
    with ZipFile(path) as z:
        key="xl/worksheets/sheet1.xml"
        if z.getinfo(key).file_size>32*1024*1024:
            raise ValueError("文件过大，请按日期分批导出。")
        buf=z.read(key)
    if b'<!' in buf:
        raise ValueError("请使用后台原始文件。")
    lines=ET.fromstring(buf).findall("{*}sheetData/{*}row")
    def values(row):
        return [c.findtext("{*}is/{*}t",default="") for c in row.findall("{*}c")[:3]]
    if not lines or values(lines[0])!=["报名编号","手机号","自报会员"]:
        raise ValueError("请使用 IT 会员核验表原件。")
    entries=[values(row) for row in lines[1:]]
    ids=set()
    for uid,phone,member in entries:
        if not re.fullmatch("R[0-9]{6,}",uid) or not re.fullmatch("1[3-9][0-9]{9}",phone) or uid in ids or member not in ("是","否","不确定","未填"):
            raise ValueError("报名编号或手机号格式异常，请重新导出。")
        ids.add(uid)
    return entries

def membership(path):
    known=Counter()
    with open(path,encoding="utf-8-sig",newline="") as f:
        data=csv.DictReader(f)
        if data.fieldnames!=["手机号"]:
            raise ValueError("请只提供一列，首行为手机号。")
        for i,item in enumerate(data,2):
            num=re.sub(r"[\s-]","",item["手机号"] or "")
            num=re.sub(r"^(?:\+86|0086)","",num)
            if not re.fullmatch("1[3-9][0-9]{9}",num) or None in item:
                raise ValueError(f"第 {i} 行格式异常，请人工核对后再执行。")
            known[num]+=1
    if not known:
        raise ValueError("会员名单为空，已停止。")
    return known

def check(source,crm,dest):
    events=rows(source)
    known=membership(crm)
    results=[]
    count=Counter()
    for uid,phone,member in events:
        n=known[phone]
        outcome="未匹配" if n==0 else "已匹配" if n==1 else "需复核"
        results.append((uid,outcome))
        count[outcome]+=1
        if (member,outcome) in (("是","未匹配"),("否","已匹配")):
            count["自报差异"]+=1
    with open(dest,"x",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["报名编号","系统结果"])
        writer.writerows(results)
    return {"报名笔数":len(results),"去重手机号数":len({v[1] for v in events}),**count}

if __name__=="__main__":
    if len(sys.argv)!=4:
        raise SystemExit("python verify.py <原始IT核验表.xlsx> <会员手机号.csv> <回传结果.csv>")
    os.umask(0o077)
    try:
        print(check(*(Path(p) for p in sys.argv[1:])))
    except (ValueError, KeyError, BadZipFile, ET.ParseError) as exc:
        raise SystemExit("核验失败，请检查原始表和输入格式。"+(str(exc) if type(exc) is ValueError else ""))
    except FileExistsError:
        raise SystemExit("输出文件已存在，请另取文件名。")
    except OSError:
        raise SystemExit("请检查文件路径与权限。")
