/* VOX.exe: 함께 들어 있는 파이썬을 이 프로그램 안에서 돌린다. 작업 관리자와 방화벽에 "VOX"로 보인다.
   VOX.exe [옵션]          →  python -m vox.host [옵션]
   VOX.exe -m 모듈 [옵션]   →  python -m 모듈 [옵션]     (서버와 터미널 도우미를 켤 때) */
#include <windows.h>
#include <shellapi.h>
#include <wchar.h>

int WINAPI wWinMain(HINSTANCE me, HINSTANCE before, PWSTR line, int show) {
    static wchar_t dir[32768], dll[32768];
    GetModuleFileNameW(NULL, dir, 32000);
    wchar_t *cut = wcsrchr(dir, L'\\');
    if (cut) *cut = 0;
    wcscpy(dll, dir);
    wcscat(dll, L"\\runtime");
    SetDllDirectoryW(dll);
    wcscat(dll, L"\\python313.dll");
    HMODULE python = LoadLibraryExW(dll, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    int (*start)(int, wchar_t **) = python ? (int (*)(int, wchar_t **))(void *)GetProcAddress(python, "Py_Main") : NULL;
    if (!start) {
        MessageBoxW(NULL, L"Some VOX files are missing. Please install VOX again.", L"VOX", MB_ICONERROR);
        return 1;
    }
    int n = 0, k = 0;
    wchar_t **in = CommandLineToArgvW(GetCommandLineW(), &n);
    wchar_t **out = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, (n + 6) * sizeof(*out));
    out[k++] = in[0];
    out[k++] = L"-X";
    out[k++] = L"utf8";
    out[k++] = L"-B";
    if (n < 2 || wcscmp(in[1], L"-m")) {
        out[k++] = L"-m";
        out[k++] = L"vox.host";
    }
    for (int i = 1; i < n; i++) out[k++] = in[i];
    return start(k, out);
}
