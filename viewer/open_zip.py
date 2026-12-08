"""Offline file selection for Windows. Does not contact any server."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog,messagebox
import webbrowser
from import_public import build

def main():
    root=tk.Tk()
    root.withdraw()
    archive=filedialog.askopenfilename(title='Apple MI 저장소 ZIP 선택',filetypes=[('ZIP','*.zip')])
    if not archive:return
    folder=filedialog.askdirectory(title='결과를 보관할 로컬 폴더 선택')
    if not folder:return
    out=Path(folder)/'AppleMI_Offline'
    try:
        n,r,f=build(archive,out)
    except Exception as e:
        messagebox.showerror('반입 실패',str(e))
        return
    messagebox.showinfo('반입 완료',f'기사 기록 {n}건, 보고 {r}건, 기존 업체·지역 조합 {f}건\n{out}')
    webbrowser.open((out/'apple_mi.html').as_uri())

if __name__=='__main__':main()
