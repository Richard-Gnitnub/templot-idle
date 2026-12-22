"""Prepare a private WinEvent observer for Free Pascal 3.2.2, without editing the original."""

import argparse
import hashlib
from pathlib import Path


BASE_SHA = "716597cce535a675622c37eea14d03cfee1d9015321d27d4e9fd563585ef31be"
OBSERVER_SHA = "99790a489245876a4cd8618b64427bd49bad389301cab15c06d759deaea69e58"


def instrument(data):
    """Return a standalone unit. The shared field order is defined in reader.FIELDS."""
    if hashlib.sha256(data).hexdigest() != BASE_SHA:
        raise ValueError("Expected the reviewed 3.2.2 winevent.pp with LF line endings")
    text = data.decode("latin1")
    decl = '    Function EventHandleThread(p : pointer) : DWord;StdCall;'
    text = text.replace(decl,r"""
    type
       TProbe564 = array[0..19] of QWord;
       PProbe564 = ^TProbe564;
       TDescribe564 = function(thread: THandle; desc: PWideChar): LongInt; stdcall;
    var
       Probe564 : PProbe564;
       Clock564 : Int64;

    procedure MarkReader564;
    var
       numeric : string[20];
       title : string[90];
       share : THandle;
       mode : DWord;
       describe : TDescribe564;
    begin
       str(GetCurrentProcessId, numeric);
       title := 'Local\TemplotWinEvent564_' + numeric + #0;
       share := CreateFileMappingA(INVALID_HANDLE_VALUE,nil,PAGE_READWRITE,0,
                 SizeOf(TProbe564),PAnsiChar(@title[1]));
       if (share=0) or (GetLastError=ERROR_ALREADY_EXISTS) then Halt(93);
       Probe564:=PProbe564(MapViewOfFile(share,FILE_MAP_WRITE,0,0,SizeOf(TProbe564)));
       if (Probe564=nil) or not QueryPerformanceFrequency(Clock564) then Halt(94);
       describe:=TDescribe564(GetProcAddress(GetModuleHandleA('kernel32.dll'),'SetThreadDescription'));
       if assigned(describe) then describe(GetCurrentThread, PWideChar(WideString('T5WinEvent')));
       Probe564^[1]:=GetCurrentThreadId;
       if StdInputHandle=0 then Probe564^[2]:=0
       else if THandle(StdInputHandle)=INVALID_HANDLE_VALUE then Probe564^[2]:=1
       else Probe564^[2]:=2;
       Probe564^[3]:=GetFileType(StdInputHandle);
       if GetConsoleMode(StdInputHandle,mode) then Probe564^[4]:=1;
       Probe564^[0]:=564002;
    end;
"""+decl)

    def sub(a, b):
        nonlocal text
        text = text.replace(a, b)

    sub('i,dwRead : DWord;\n      begin','''i,dwRead : DWord;
         verdict,err564 : DWord;
         readOK564 : WinBool;
         t0,t1 : Int64;
      begin
         MarkReader564;''')
    sub('WaitForSingleObject(StdInputHandle,INFINITE);','''Inc(Probe564^[5]);
              QueryPerformanceCounter(t0);
              verdict:=WaitForSingleObject(StdInputHandle,INFINITE);
              if verdict=WAIT_FAILED then err564:=GetLastError;
              QueryPerformanceCounter(t1);
              if verdict=WAIT_OBJECT_0 then Inc(Probe564^[6])
              else if verdict=WAIT_FAILED then begin
                 Probe564^[14]:=err564;
                 if err564=ERROR_INVALID_HANDLE then Inc(Probe564^[7]) else Inc(Probe564^[8]);
              end else Inc(Probe564^[9]);
              if (t1-t0)*1000<Clock564 then Inc(Probe564^[16]);''')
    sub('if ReadConsoleInput(StdInputHandle,ir[0],irsize,dwRead) then','''Inc(Probe564^[10]);
                   QueryPerformanceCounter(t0);
                   readOK564:=ReadConsoleInput(StdInputHandle,ir[0],irsize,dwRead);
                   if not readOK564 then err564:=GetLastError;
                   QueryPerformanceCounter(t1);
                   if readOK564 then Inc(Probe564^[11])
                   else begin
                      Probe564^[15]:=err564;
                      if err564=ERROR_INVALID_HANDLE then Inc(Probe564^[12]) else Inc(Probe564^[13]);
                   end;
                   if (t1-t0)*1000<Clock564 then Inc(Probe564^[17]);
                   if readOK564 then''')

    result = text.encode("latin1")
    if hashlib.sha256(result).hexdigest() != OBSERVER_SHA:
        raise ValueError("Unexpected generated unit")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("output", type=Path, help="New private copy outside the repository")
    args = parser.parse_args()
    generated = instrument(args.original.read_bytes())
    with args.output.open("xb") as f:
        f.write(generated)
