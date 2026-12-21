// Exercise the probe against our own Win32 controls without launching Templot.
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
    return failures ? 1 : 0;
}
