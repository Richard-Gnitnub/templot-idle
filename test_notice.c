// Exercise our own Win32 controls and shared counters without launching Templot.
#define main probe_entry
#include "probe.c"
#undef main

static HWND button(HWND box, const char *label, int id, int x) {
    DWORD style = WS_CHILD | WS_VISIBLE | (*label ? BS_PUSHBUTTON : BS_OWNERDRAW);
    return CreateWindowA("Button", label, style, x, 30, 100, 20,
                         box, (HMENU)(INT_PTR)id, NULL, NULL);
}

static int check(const char *name, const char *label, int id,
                 const char *second, int expected) {
    HWND box = CreateWindowA("FakeNotice", "Templot5", WS_OVERLAPPEDWINDOW | WS_VISIBLE,
                             100, 100, 500, 200, NULL, NULL, NULL, NULL);
    int pass = 0;
    if (!box) goto done;
    HWND first = button(box, label, id, 5);
    if (!first || (second && !button(box, second, IDCANCEL, 130))) goto done;

    View v = {.pid = GetCurrentProcessId()};
    windows(box, (LPARAM)&v);
    if (v.dialog != box || !v.stage || strcmp(v.stage, "notice")) goto done;
    BOOL attempted = press(&v, GetTickCount64() + 2000, 1);
    // Count clicks on either button, including any unexpected second click.
    MSG msg;
    int clicks = 0;
    while (PeekMessageA(&msg, NULL, BM_CLICK, BM_CLICK, PM_REMOVE)) {
        if (msg.hwnd != first) goto done;
        clicks++;
    }
    pass = !!attempted == expected && clicks == expected;
done:
    if (box) DestroyWindow(box);
    printf("%s %s\n", pass ? "PASS" : "FAIL", name);
    return !pass;
}

static int expect(const char *name, BOOL pass) {
    printf("%s %s\n", pass ? "PASS" : "FAIL", name);
    return !pass;
}

static int check_trace(void) {
    DWORD pid = GetCurrentProcessId();
    char name[64];
    snprintf(name, sizeof name, "Local\\TemplotIdle564_%lu", (unsigned long)pid);
    const volatile ULONGLONG *view = trace_open(pid, FALSE);
    int failures = expect("trace missing mapping", !view);
    if (view) {
        UnmapViewOfFile((const void *)view);
        return failures;
    }
    LARGE_INTEGER frequency;
    if (!QueryPerformanceFrequency(&frequency)) return 1;
    HANDLE map = CreateFileMappingA(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE, 0,
                                    32 * sizeof(ULONGLONG), name);
    if (!map) return 1;
    volatile ULONGLONG *writer = MapViewOfFile(map, FILE_MAP_WRITE, 0, 0, 0);
    view = trace_open(pid, FALSE);
    CloseHandle(map);
    ULONGLONG before[TRACE_VALUES], after[TRACE_VALUES];
    HANDLE thread = GetCurrentThread();
    if (!writer || !view) {
        failures += expect("trace mapping setup", FALSE);
        goto done;
    }
    writer[2] = frequency.QuadPart;
    failures += expect("trace bad sentinel", !trace_snapshot(view, thread, before));
    writer[0] = 564001;
    writer[1] = 2;
    failures += expect("trace bad console flag", !trace_snapshot(view, thread, before));
    writer[1] = 0;
    writer[2]++;
    failures += expect("trace bad frequency", !trace_snapshot(view, thread, before));
    writer[2] = frequency.QuadPart;
    writer[3] = 7;
    writer[31] = 9;
    if (!trace_snapshot(view, thread, before)) {
        failures += expect("trace initial snapshot", FALSE);
        goto done;
    }
    writer[1] = 1;
    failures += expect("trace changed header", trace_snapshot(view, thread, after)
                       && !trace_delta(before, after));
    writer[1] = 0;
    writer[31] = 8;
    failures += expect("trace decreasing total", trace_snapshot(view, thread, after)
                       && !trace_delta(before, after));
    writer[31] = 15;
    writer[3] += 1ULL << 35;
    failures += expect("trace 64-bit deltas", trace_snapshot(view, thread, after)
                       && trace_delta(before, after) && after[0] == 564001
                       && after[1] == 0 && after[2] == (ULONGLONG)frequency.QuadPart
                       && after[3] == (1ULL << 35) && after[31] == 6
                       && (!under_wine() || after[32] == 0));
    before[32] = 100;
    memcpy(after, before, sizeof before);
    after[32] = 99;
    failures += expect("trace decreasing thread time", !trace_delta(before, after));
done:
    if (view) UnmapViewOfFile((const void *)view);
    if (writer) UnmapViewOfFile((void *)writer);
    return failures;
}

static int check_reader(void) {
    DWORD pid = GetCurrentProcessId();
    char name[64];
    snprintf(name, sizeof name, "Local\\TemplotWinEvent564_%lu", (unsigned long)pid);
    HANDLE map = CreateFileMappingA(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE,
                                    0, 20 * sizeof(ULONGLONG), name);
    if (!map) return 1;
    volatile ULONGLONG *writer = MapViewOfFile(map, FILE_MAP_WRITE, 0, 0, 0);
    const volatile ULONGLONG *view = trace_open(pid, TRUE);
    CloseHandle(map);
    int failures = expect("reader mapping", writer && view);
    if (writer && view) {
        ULONGLONG first[READER_USED], last[READER_USED];
        writer[0] = 564002;
        writer[1] = GetCurrentThreadId();
        writer[6] = 4;
        writer[12] = 4;
        writer[15] = ERROR_INVALID_HANDLE;
        reader_snapshot(view, GetCurrentThread(), first);
        writer[1]++;
        reader_snapshot(view, GetCurrentThread(), last);
        failures += expect("reader rejects changed thread", !reader_delta(first, last));
        writer[1]--;
        writer[6] = 3;
        reader_snapshot(view, GetCurrentThread(), last);
        failures += expect("reader rejects decreasing count", !reader_delta(first, last));
        writer[6] = 13;
        writer[12] = 13;
        reader_snapshot(view, GetCurrentThread(), last);
        failures += expect("reader keeps last error and counts new failures",
                           reader_delta(first, last) && last[6] == 9 && last[12] == 9
                           && last[15] == ERROR_INVALID_HANDLE);
    }
    if (view) UnmapViewOfFile((const void *)view);
    if (writer) UnmapViewOfFile((void *)writer);
    return failures;
}

int main(void) {
    WNDCLASSA wc = {.lpfnWndProc = DefWindowProcA, .hInstance = GetModuleHandleA(NULL),
                    .lpszClassName = "FakeNotice"};
    if (!RegisterClassA(&wc)) return 2;
    int failures = 0;
    failures += check("blank owner drawn", "", 0, NULL, 1);
    failures += check("visible OK", "OK", IDOK, NULL, 1);
    failures += check("mnemonic OK", "&OK", IDOK, NULL, 1);
    failures += check("Templot OK with ID zero", "OK", 0, NULL, 1);
    failures += check("mnemonic OK with ID zero", "&OK", 0, NULL, 1);
    failures += check("unrecognised ID", "OK", IDABORT, NULL, 0);
    failures += check("cancel with ID zero", "Cancel", 0, NULL, 0);
    failures += check("two choices with ID zero", "OK", 0, "Cancel", 0);
    failures += check("wrong id", "OK", IDCANCEL, NULL, 0);
    failures += check("blank cancel", "", IDCANCEL, NULL, 0);
    failures += check("cancel only", "Cancel", IDCANCEL, NULL, 0);
    failures += check("two choices", "OK", IDOK, "Cancel", 0);
    failures += check("two blank", "", 0, "", 0);
    failures += check("blank and cancel", "", 0, "Cancel", 0);
    failures += check_trace();
    failures += check_reader();
    return failures ? 1 : 0;
}
