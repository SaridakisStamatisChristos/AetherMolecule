"""Worker process resource ceilings: hard POSIX address-space and Windows Job Object where supported."""
import os
import sys
import ctypes

CAP=2*1024**3
_JOB=None

def worker_limits():
    global _JOB
    if sys.platform.startswith("linux"):
        import resource
        old=resource.getrlimit(resource.RLIMIT_AS)
        hard=old[1]
        cap=min(CAP,hard) if hard!=resource.RLIM_INFINITY else CAP
        resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
        return {"mode":"hard_address_space","bytes":cap}
    if os.name=="nt":
        from ctypes import wintypes as w
        class Basic(ctypes.Structure):
            _fields_=[("PerProcessUserTimeLimit",ctypes.c_longlong),("PerJobUserTimeLimit",ctypes.c_longlong),
                      ("LimitFlags",w.DWORD),("MinimumWorkingSetSize",ctypes.c_size_t),("MaximumWorkingSetSize",ctypes.c_size_t),
                      ("ActiveProcessLimit",w.DWORD),("Affinity",ctypes.c_size_t),("PriorityClass",w.DWORD),("SchedulingClass",w.DWORD)]
        class Io(ctypes.Structure):
            _fields_=[(x,ctypes.c_ulonglong) for x in ("ReadOperationCount","WriteOperationCount","OtherOperationCount","ReadTransferCount","WriteTransferCount","OtherTransferCount")]
        class Extended(ctypes.Structure):
            _fields_=[("BasicLimitInformation",Basic),("IoInfo",Io),("ProcessMemoryLimit",ctypes.c_size_t),("JobMemoryLimit",ctypes.c_size_t),
                      ("PeakProcessMemoryUsed",ctypes.c_size_t),("PeakJobMemoryUsed",ctypes.c_size_t)]
        k=ctypes.WinDLL("kernel32",use_last_error=True)
        k.CreateJobObjectW.argtypes=[ctypes.c_void_p,w.LPCWSTR];k.CreateJobObjectW.restype=w.HANDLE
        k.GetCurrentProcess.restype=w.HANDLE
        k.SetInformationJobObject.argtypes=[w.HANDLE,ctypes.c_int,ctypes.c_void_p,w.DWORD];k.SetInformationJobObject.restype=w.BOOL
        k.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE];k.AssignProcessToJobObject.restype=w.BOOL
        k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
        job=k.CreateJobObjectW(None,None)
        if job:
            info=Extended();info.BasicLimitInformation.LimitFlags=0x100|0x2000;info.ProcessMemoryLimit=CAP
            if k.SetInformationJobObject(job,9,ctypes.byref(info),ctypes.sizeof(info)) and k.AssignProcessToJobObject(job,k.GetCurrentProcess()):
                _JOB=job
                return {"mode":"hard_windows_job","bytes":CAP}
            k.CloseHandle(job)
        if os.environ.get("AMOL_REQUIRE_HARD_MEMORY")=="1":
            return {"mode":"unsupported","bytes":CAP}
        return {"mode":"parent_working_set_monitor","bytes":CAP}
    return {"mode":"unsupported","bytes":CAP}

def rss(pid):
    if sys.platform.startswith("linux"):
        try:
            with open(f"/proc/{pid}/status") as f:
                for line in f:
                    if line.startswith("VmRSS:"):return int(line.split()[1])*1024
        except (FileNotFoundError,ProcessLookupError,PermissionError):return None
    if os.name=="nt":
        from ctypes import wintypes as w
        class Counters(ctypes.Structure):
            _fields_=[("cb",w.DWORD),("PageFaultCount",w.DWORD)]+[(x,ctypes.c_size_t) for x in
                ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
        k=ctypes.WinDLL("kernel32",use_last_error=True);ps=ctypes.WinDLL("psapi",use_last_error=True)
        k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
        k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
        ps.GetProcessMemoryInfo.argtypes=[w.HANDLE,ctypes.c_void_p,w.DWORD];ps.GetProcessMemoryInfo.restype=w.BOOL
        handle=k.OpenProcess(0x1000|0x0010,False,pid)
        if not handle:return None
        try:
            c=Counters();c.cb=ctypes.sizeof(c)
            return c.WorkingSetSize if ps.GetProcessMemoryInfo(handle,ctypes.byref(c),c.cb) else None
        finally:k.CloseHandle(handle)
    return None
