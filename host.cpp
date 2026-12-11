// UPI-Hub v2: jendela Win32 + WebView2.
// C++ hanya presentation layer (jendela, webview, tray, notifikasi, download).
// Semua logika ada di server.py (Python), UI disajikan dari server lokal.
//
// Webview di jendela ini:
//   [0] UI   -> http://127.0.0.1:8765/dashboard.html  (dashboard tugas/absensi/IPK)
//   [1] SIAK -> https://student.upi.edu/home           (auto-login CAS)
//   [2] SPOT -> https://spot.upi.edu/                  (auto-login Keycloak + fetch scrape)
//
// Bridge:
//   - UI -> host : navigasi custom "upihub://..." (open url di tab SPOT, settings, dsb)
//   - host -> SPOT : ExecuteScript fetch() untuk scrape (lolos Cloudflare)
//   - host -> UI   : POST /api/host/scrape selesai -> UI reload sendiri
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <objidl.h>
#include <gdiplus.h>
#include <shellapi.h>
#include <shlobj.h>
#include <winhttp.h>
#include <wrl/implements.h>
#include <wrl/event.h>
#include <WebView2.h>
#include <string>
#include <algorithm>
#include <fstream>
#include <sstream>
#include <chrono>
#include <functional>
#include <vector>
#include <memory>

#pragma comment(lib, "winhttp.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "gdiplus.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "oleaut32.lib")

using Microsoft::WRL::ComPtr;
using Microsoft::WRL::Callback;
using Microsoft::WRL::Make;

// ------------------------------------------------------------------
// Konstanta
// ------------------------------------------------------------------
static const wchar_t* kUIBase   = L"http://127.0.0.1:8765";
static const wchar_t* kDashURL  = L"http://127.0.0.1:8765/dashboard.html";
static const wchar_t* kSetURL   = L"http://127.0.0.1:8765/settings.html";
static const wchar_t* kSIAK     = L"https://student.upi.edu/home";
static const wchar_t* kSPOT     = L"https://spot.upi.edu/";
static const int      kSidebar  = 76;

// ------------------------------------------------------------------
// Util string
// ------------------------------------------------------------------
static std::wstring Widen(const std::string& s) {
  if (s.empty()) return L"";
  int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
  std::wstring w(n, L'\0');
  MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), &w[0], n);
  return w;
}
static std::string Narrow(const std::wstring& w) {
  if (w.empty()) return "";
  int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
  std::string s(n, '\0');
  WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), &s[0], n, nullptr, nullptr);
  return s;
}
static std::wstring JsEscape(const std::wstring& s) {
  std::wstring out;
  for (wchar_t c : s) {
    if (c == L'\\' || c == L'"') { out += L'\\'; out += c; }
    else if (c == L'\n') out += L"\\n";
    else if (c == L'\r') out += L"\\r";
    else out += c;
  }
  return out;
}
static std::wstring Lower(std::wstring s) {
  std::transform(s.begin(), s.end(), s.begin(), ::towlower);
  return s;
}

// ------------------------------------------------------------------
// HTTP client ke server Python (localhost)
// ------------------------------------------------------------------
static std::string HttpLocal(const wchar_t* method, const wchar_t* path,
                             const std::string& body = "",
                             const std::string& token = "",
                             long* status_out = nullptr) {
  std::string result;
  HINTERNET session = WinHttpOpen(L"UPI-Hub-Host/2.0",
                                  WINHTTP_ACCESS_TYPE_NO_PROXY,
                                  WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
  if (!session) return result;
  HINTERNET conn = WinHttpConnect(session, L"127.0.0.1", 8765, 0);
  HINTERNET req = conn ? WinHttpOpenRequest(conn, method, path, nullptr,
                                            WINHTTP_NO_REFERER,
                                            WINHTTP_DEFAULT_ACCEPT_TYPES, 0) : nullptr;
  if (req) {
    std::wstring headers;
    if (!token.empty()) headers += L"X-Token: " + Widen(token) + L"\r\n";
    if (!body.empty()) headers += L"Content-Type: application/json\r\n";
    const LPVOID data = body.empty() ? WINHTTP_NO_REQUEST_DATA : (LPVOID)body.data();
    const DWORD len = (DWORD)body.size();
    if (WinHttpSendRequest(req, headers.empty() ? WINHTTP_NO_ADDITIONAL_HEADERS : headers.c_str(),
                           headers.empty() ? 0 : (DWORD)-1L, data, len, len, 0) &&
        WinHttpReceiveResponse(req, nullptr)) {
      if (status_out) {
        DWORD code = 0, size = sizeof(code);
        WinHttpQueryHeaders(req, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                            WINHTTP_HEADER_NAME_BY_INDEX, &code, &size, WINHTTP_NO_HEADER_INDEX);
        *status_out = code;
      }
      char buf[8192];
      DWORD got = 0;
      while (WinHttpReadData(req, buf, sizeof(buf), &got) && got > 0)
        result.append(buf, got);
    }
    WinHttpCloseHandle(req);
  }
  if (conn) WinHttpCloseHandle(conn);
  WinHttpCloseHandle(session);
  return result;
}

static std::string ReadToken() {
  wchar_t temp[MAX_PATH] = {};
  GetEnvironmentVariableW(L"TEMP", temp, MAX_PATH);
  std::wstring p = std::wstring(temp) + L"\\upi-hub\\token.txt";
  HANDLE f = CreateFileW(p.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                         OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (f == INVALID_HANDLE_VALUE) return "";
  char buf[128] = {};
  DWORD read = 0;
  ReadFile(f, buf, sizeof(buf) - 1, &read, nullptr);
  CloseHandle(f);
  std::string tok(buf, read);
  while (!tok.empty() && (tok.back() == '\n' || tok.back() == '\r' ||
                          tok.back() == ' ' || tok.back() == '\t'))
    tok.pop_back();
  return tok;
}

// JSON escape untuk body sederhana
static std::string JsonEscape(const std::string& s) {
  std::string out;
  for (char c : s) {
    switch (c) {
      case '"': out += "\\\""; break;
      case '\\': out += "\\\\"; break;
      case '\n': out += "\\n"; break;
      case '\r': out += "\\r"; break;
      case '\t': out += "\\t"; break;
      default:
        if ((unsigned char)c < 0x20) {
          char b[8]; sprintf_s(b, "\\u%04x", c); out += b;
        } else out += c;
    }
  }
  return out;
}

static bool JsonHasTrue(const std::string& json, const char* key) {
  std::string k = std::string("\"") + key + "\":";
  size_t p = json.find(k);
  if (p == std::string::npos) return false;
  p += k.size();
  while (p < json.size() && (json[p] == ' ' || json[p] == '\t')) p++;
  return json.compare(p, 4, "true") == 0;
}

static std::string JsonFindStr(const std::string& json, const char* key, size_t& pos) {
  std::string k = std::string("\"") + key + "\":";
  size_t p = json.find(k, pos);
  if (p == std::string::npos) { pos = std::string::npos; return ""; }
  p += k.size();
  while (p < json.size() && (json[p] == ' ' || json[p] == '\t')) p++;
  if (p >= json.size() || json[p] != '"') { pos = p; return ""; }
  p++;
  std::string out;
  for (; p < json.size(); ++p) {
    if (json[p] == '"') { pos = p + 1; return out; }
    if (json[p] == '\\' && p + 1 < json.size()) {
      char n = json[++p];
      if (n == 'n') out += '\n';
      else if (n == 'r') out += '\r';
      else if (n == 't') out += '\t';
      else out += n;
    } else {
      out += json[p];
    }
  }
  pos = std::string::npos;
  return out;
}

// ------------------------------------------------------------------
// App state
// ------------------------------------------------------------------
struct Portal {
  ComPtr<ICoreWebView2Controller> controller;
  ComPtr<ICoreWebView2> webview;
  std::wstring label;   // "ui", "siak", "spot"
  std::wstring loginScriptId;
  bool visible = false;
};

struct DownloadInfo {
  std::wstring name;
  std::wstring path;
  ComPtr<ICoreWebView2DownloadOperation> op;
};

struct App {
  HWND hwnd = nullptr;
  std::wstring activeLabel = L"ui";
  int hoverBtn = -1;
  int downBtn = -1;
  bool trackingMouse = false;
  Portal ui, siak, spot;
  Portal* active = nullptr;     // portal tampil
  std::wstring token;           // token server python
  bool serverUp = false;
  bool scraping = false;
  bool quitting = false;
  NOTIFYICONDATAW nid = {};
  HICON icon = nullptr;
  ComPtr<ICoreWebView2Environment> env;

  // ---- scrape orchestration state ----
  struct ScrapeJob {
    std::wstring kind;          // mhs | course | topic
    std::wstring url;
    std::wstring cid, name, tid;
  };
  std::vector<ScrapeJob> queue;
  bool background = false;
  DownloadInfo dl;

  std::function<void()> onDone; // callback ChainComplete
};
static App g;

// Definisi tipe job di luar struct supaya forward-declare mudah.
using ScrapeJob = App::ScrapeJob;

// ------------------------------------------------------------------
// Forward declarations
// ------------------------------------------------------------------
static void ShowPortal(const wchar_t* label);
static void StartScrape(bool background);
static void ScrapePump();
static void Notify(const std::wstring& title, const std::wstring& body);
static void PushScrapeResult(const ScrapeJob& job, const std::string& htmlTugas,
                             const std::string& htmlMateri);

// Background checker (UI-thread saja! WebView2 tidak boleh disentuh thread lain)
static const UINT kBgTimerId = 77;
static const UINT kSyncPollTimerId = 78;
static const int  kCmdHotkeyId = 901;
static void BackgroundCheckNow();
static bool STATE_UI_SYNC_REQUESTED();
static bool STATE_UI_SIAK_SYNC_REQUESTED();
static void SyncSiakSchedule();
// ------------------------------------------------------------------
// Tray & notifications
// ------------------------------------------------------------------
static void TrayInit(HWND hwnd) {
  g.nid.cbSize = sizeof(NOTIFYICONDATAW);
  g.nid.hWnd = hwnd;
  g.nid.uID = 1;
  g.nid.uFlags = NIF_ICON | NIF_MESSAGE | NIF_TIP;
  g.nid.uCallbackMessage = WM_USER + 1;
  if (g.icon) { g.nid.hIcon = g.icon; }
  else { g.nid.hIcon = LoadIcon(nullptr, IDI_APPLICATION); }
  wcscpy_s(g.nid.szTip, L"UPI-Hub · Berjalan di latar belakang");
  Shell_NotifyIconW(NIM_ADD, &g.nid);
}

static void TrayRemove() {
  if (g.nid.uID) Shell_NotifyIconW(NIM_DELETE, &g.nid);
}

static void Notify(const std::wstring& title, const std::wstring& body) {
  g.nid.uFlags = NIF_INFO;
  wcsncpy_s(g.nid.szInfoTitle, title.c_str(), _TRUNCATE);
  wcsncpy_s(g.nid.szInfo, body.c_str(), _TRUNCATE);
  g.nid.dwInfoFlags = NIIF_INFO;
  Shell_NotifyIconW(NIM_MODIFY, &g.nid);
  g.nid.uFlags = NIF_ICON | NIF_MESSAGE | NIF_TIP;  // pulihkan
}

// ------------------------------------------------------------------
// Diagnostik (port diag() + dump() dari main.rs Tauri 1.2):
//   diag: append log ke %TEMP%\upi-hub\scrape.log
//   dump: simpan HTML mentah ke %TEMP%\upi-hub\dump\<nama>.html
// ------------------------------------------------------------------
static void Diag(const std::string& msg) {
  char temp[MAX_PATH] = {};
  GetEnvironmentVariableA("TEMP", temp, MAX_PATH);
  std::string dir = std::string(temp) + "\\upi-hub";
  CreateDirectoryA(dir.c_str(), nullptr);
  std::string path = dir + "\\scrape.log";
  HANDLE f = CreateFileA(path.c_str(), FILE_APPEND_DATA, FILE_SHARE_READ, nullptr,
                         OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (f != INVALID_HANDLE_VALUE) {
    SYSTEMTIME st;
    GetLocalTime(&st);
    char line[2048];
    int n = sprintf_s(line, "[%02d:%02d:%02d] %s\r\n", st.wHour, st.wMinute, st.wSecond, msg.c_str());
    DWORD written = 0;
    WriteFile(f, line, (DWORD)n, &written, nullptr);
    CloseHandle(f);
  }
}

static void DumpHtml(const std::string& name, const std::string& html) {
  char temp[MAX_PATH] = {};
  GetEnvironmentVariableA("TEMP", temp, MAX_PATH);
  std::string dir = std::string(temp) + "\\upi-hub\\dump";
  CreateDirectoryA(dir.c_str(), nullptr);
  std::string path = dir + "\\" + name;
  HANDLE f = CreateFileA(path.c_str(), GENERIC_WRITE, 0, nullptr,
                         CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (f != INVALID_HANDLE_VALUE) {
    DWORD written = 0;
    WriteFile(f, html.data(), (DWORD)html.size(), &written, nullptr);
    CloseHandle(f);
  }
}

// ------------------------------------------------------------------
// Scrape orchestration:
//   1. POST /api/scrape/begin            -> { next: [jobs] }
//   2. untuk tiap job: ExecuteScript fetch di webview SPOT
//   3. POST /api/scrape/push {kind,...}  -> { next: [more jobs] | done }
//   4. selesai: POST /api/host/notify ambil notif, tampilkan toast
// ------------------------------------------------------------------
static void StartScrape(bool background) {
  Diag(std::string("host: StartScrape dipanggil (bg=") + (background ? "true" : "false")
       + std::string(", scraping=") + (g.scraping ? "true" : "false")
       + std::string(", webview=") + (g.spot.webview ? "ada" : "NULL") + ")");
  if (g.scraping) return;
  if (!g.spot.webview) { Diag("scrape batal: webview SPOT belum siap"); return; }
  g.scraping = true;
  g.background = background;

  // Cek login ala Rust 1.2: fetch /mhs duluan adalah pekerjaan server; di sini
  // cukup pastikan halaman SPOT sedang tidak di halaman login Keycloak.
  {
    struct Ctx { std::wstring url; bool done = false; };
    auto ctx = std::make_shared<Ctx>();
    auto h = Callback<ICoreWebView2ExecuteScriptCompletedHandler>(
      [ctx](HRESULT hr, LPCWSTR res) -> HRESULT {
        if (SUCCEEDED(hr) && res) ctx->url = res;
        ctx->done = true;
        return S_OK;
      });
    g.spot.webview->ExecuteScript(L"location.href", h.Get());
    DWORD t0 = GetTickCount();
    while (!ctx->done && GetTickCount() - t0 < 3000) {
      MSG m;
      while (PeekMessageW(&m, nullptr, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessageW(&m); }
      if (!ctx->done) Sleep(20);
    }
    std::wstring cur = ctx->url;
    if (cur.size() >= 2 && cur.front() == L'"' && cur.back() == L'"')
      cur = cur.substr(1, cur.size() - 2);
    if (cur.find(L"sso.upi.edu") != std::wstring::npos ||
        cur.find(L"periksa.upi.edu") != std::wstring::npos ||
        cur.find(L"keycloak") != std::wstring::npos ||
        cur.find(L"/realms/") != std::wstring::npos) {
      Diag("host: SPOT masih di halaman login -> scrape batal, minta user login");
      g.scraping = false;
      Notify(L"UPI-Hub", L"Belum login ke SPOT. Buka tab SPOT dulu, lalu Sync lagi.");
      return;
    }
  }

  std::string body = background ? "{\"background\":true}" : "{\"background\":false}";
  long code = 0;
  std::string resp = HttpLocal(L"POST", L"/api/scrape/begin", body, Narrow(g.token), &code);
  if (code != 200 || !JsonHasTrue(resp, "ok")) {
    Diag("host: begin ditolak server: " + resp.substr(0, 200));
    g.scraping = false;
    return;
  }

  // parse "next": [{kind,url,cid,name,tid}]
  g.queue.clear();
  size_t pos = resp.find("\"next\"");
  if (pos != std::string::npos) {
    // parsing ringan: cari tiap { ... } dalam array next
    size_t arrStart = resp.find('[', pos);
    size_t arrEnd = resp.find(']', arrStart);
    if (arrStart != std::string::npos && arrEnd != std::string::npos) {
      std::string arr = resp.substr(arrStart, arrEnd - arrStart);
      size_t i = 0;
      while ((i = arr.find('{', i)) != std::string::npos) {
        size_t j = arr.find('}', i);
        if (j == std::string::npos) break;
        std::string obj = arr.substr(i, j - i + 1);
        auto get = [&](const char* key) -> std::string {
          std::string k = std::string("\"") + key + "\":";
          size_t p = obj.find(k);
          if (p == std::string::npos) return "";
          p += k.size();
          while (p < obj.size() && obj[p] == ' ') p++;
          if (p < obj.size() && obj[p] == '"') {
            size_t e = obj.find('"', p + 1);
            return obj.substr(p + 1, e - p - 1);
          }
          size_t e = obj.find_first_of(",}", p);
          return obj.substr(p, e - p);
        };
        ScrapeJob job;
        job.kind = Widen(get("kind"));
        job.url  = Widen(get("url"));
        job.cid  = Widen(get("cid"));
        job.tid  = Widen(get("tid"));
        job.name = Widen(get("name"));
        g.queue.push_back(job);
        i = j;
      }
    }
  }
  ScrapePump();
}

// ------------------------------------------------------------------
// Base64 decode (hasil fetch dari webview dikirim sebagai base64
// agar bebas dari masalah escape JSON/HTML di semua lapisan)
// ------------------------------------------------------------------
static std::string B64Decode(const std::string& in) {
  auto val = [](char c) -> int {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
  };
  std::string out;
  int buf = 0, bits = 0;
  for (char c : in) {
    if (c == '=') break;  // padding -> selesai
    int v = val(c);
    if (v < 0) continue;
    buf = (buf << 6) | v;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      out += (char)((buf >> bits) & 0xFF);
    }
  }
  return out;
}

// Helper sinkron untuk menjalankan JS di UI thread dengan shared_ptr (bebas use-after-free).
static bool EvalJsSync(ICoreWebView2* wv, const std::wstring& script, std::wstring& out, DWORD timeoutMs = 5000) {
  if (!wv) return false;
  struct Ctx { std::wstring res; bool done = false; };
  auto ctx = std::make_shared<Ctx>();
  auto h = Callback<ICoreWebView2ExecuteScriptCompletedHandler>(
    [ctx](HRESULT hr, LPCWSTR resultAsJson) -> HRESULT {
      if (SUCCEEDED(hr) && resultAsJson) ctx->res = resultAsJson;
      ctx->done = true;
      return S_OK;
    });
  if (FAILED(wv->ExecuteScript(script.c_str(), h.Get()))) return false;
  DWORD t0 = GetTickCount();
  while (!ctx->done && GetTickCount() - t0 < timeoutMs) {
    MSG msg;
    while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
      TranslateMessage(&msg);
      DispatchMessageW(&msg);
    }
    if (!ctx->done) Sleep(20);
  }
  if (!ctx->done) return false;
  out = ctx->res;
  return true;
}

static std::wstring UnquoteJsString(const std::wstring& r_in) {
  std::wstring r = r_in;
  if (r.size() >= 2 && r.front() == L'"' && r.back() == L'"')
    r = r.substr(1, r.size() - 2);
  std::wstring un;
  for (size_t i = 0; i < r.size(); ++i) {
    if (r[i] == L'\\' && i + 1 < r.size()) {
      wchar_t n = r[i + 1];
      if (n == L'"' || n == L'\\' || n == L'/') { un += n; ++i; }
      else if (n == L'n') { un += L'\n'; ++i; }
      else if (n == L't') { un += L'\t'; ++i; }
      else if (n == L'r') { ++i; }
      else un += r[i];
    } else un += r[i];
  }
  return un;
}

// fetch helper: jalankan fetch(credentials=include) di webview SPOT.
// Catatan: ICoreWebView2::ExecuteScript tidak menunggu Promise, jadi fetch
// menulis hasil ke window.__upihubFetchRes lalu kita poll dari UI thread.
static bool WebviewFetch(const std::wstring& url, std::string& out) {
  if (!g.spot.webview) return false;
  std::wstring kick =
    L"(function(){"
    L"window.__upihubFetchRes=null;"
    L"function b64(s){var e=new TextEncoder().encode(s);var r='';"
    L"for(var i=0;i<e.length;i++)r+=String.fromCharCode(e[i]);return btoa(r);}"
    L"fetch('" + JsEscape(url) + L"',{credentials:'include'})"
    L".then(function(r){return r.text().then(function(t){"
    L"window.__upihubFetchRes=r.status+'|'+b64(t);});})"
    L".catch(function(e){window.__upihubFetchRes='0|ERR:'+String(e);});"
    L"return 'ok';})()";

  std::wstring ack;
  if (!EvalJsSync(g.spot.webview.Get(), kick, ack, 5000)) {
    Diag("host: WebviewFetch kick gagal");
    return false;
  }

  DWORD start = GetTickCount();
  std::wstring un;
  while (GetTickCount() - start < 30000) {
    MSG msg;
    while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
      TranslateMessage(&msg);
      DispatchMessageW(&msg);
    }
    std::wstring raw;
    if (EvalJsSync(g.spot.webview.Get(), L"window.__upihubFetchRes||''", raw, 3000)) {
      std::wstring val = UnquoteJsString(raw);
      if (!val.empty()) { un = val; break; }
    }
    Sleep(20);
  }
  if (un.empty()) {
    Diag("host: WebviewFetch timeout: " + Narrow(url));
    return false;
  }
  size_t pipe = un.find(L'|');
  if (pipe == std::wstring::npos) {
    Diag("host: WebviewFetch format aneh: " + Narrow(un.substr(0, 120)));
    return false;
  }
  int status = _wtoi(un.substr(0, pipe).c_str());
  std::wstring rest = un.substr(pipe + 1);
  if (status == 0) {
    Diag("host: WebviewFetch error JS: " + Narrow(rest));
    return false;
  }
  std::string b64(rest.begin(), rest.end());
  out = B64Decode(b64);
  if (status < 200 || status >= 300 || out.empty()) {
    Diag("host: WebviewFetch HTTP " + std::to_string(status) + " len=" + std::to_string(out.size()));
    return false;
  }
  return true;
}

static void PushScrapeResult(const ScrapeJob& job, const std::string& htmlTugas,
                             const std::string& htmlMateri) {
  std::string body = "{\"kind\":\"" + Narrow(job.kind) + "\"";
  if (job.cid.size()) body += ",\"cid\":\"" + Narrow(job.cid) + "\"";
  if (job.tid.size()) body += ",\"tid\":\"" + Narrow(job.tid) + "\"";
  if (job.name.size()) body += ",\"name\":\"" + JsonEscape(Narrow(job.name)) + "\"";
  if (job.kind == L"mhs" || job.kind == L"course" || job.kind == L"monitoring")
    body += ",\"html\":\"" + JsonEscape(htmlTugas) + "\"";
  if (job.kind == L"topic") {
    body += ",\"tugas_html\":\"" + JsonEscape(htmlTugas) + "\"";
    if (!htmlMateri.empty()) body += ",\"materi_html\":\"" + JsonEscape(htmlMateri) + "\"";
    else body += ",\"materi_html\":null";
  }
  body += "}";
  long code = 0;
  std::string resp = HttpLocal(L"POST", L"/api/scrape/push", body, Narrow(g.token), &code);
  if (code != 200) { g.queue.clear(); return; }

  // next jobs?
  size_t pos = resp.find("\"next\"");
  if (pos != std::string::npos) {
    size_t arrStart = resp.find('[', pos);
    if (arrStart != std::string::npos) {
      int depth = 0;
      bool inStr = false;
      size_t arrEnd = std::string::npos;
      for (size_t k = arrStart; k < resp.size(); ++k) {
        char ch = resp[k];
        if (ch == '"' && (k == 0 || resp[k - 1] != '\\')) inStr = !inStr;
        else if (!inStr) {
          if (ch == '[') depth++;
          else if (ch == ']' && --depth == 0) { arrEnd = k; break; }
        }
      }
      if (arrEnd != std::string::npos) {
        std::string arr = resp.substr(arrStart, arrEnd - arrStart + 1);
        size_t i = 0;
        while ((i = arr.find('{', i)) != std::string::npos) {
          int objDepth = 0;
          bool objStr = false;
          size_t j = std::string::npos;
          for (size_t k = i; k < arr.size(); ++k) {
            char ch = arr[k];
            if (ch == '"' && (k == 0 || arr[k - 1] != '\\')) objStr = !objStr;
            else if (!objStr) {
              if (ch == '{') objDepth++;
              else if (ch == '}' && --objDepth == 0) { j = k; break; }
            }
          }
          if (j == std::string::npos) break;
          std::string obj = arr.substr(i, j - i + 1);
          auto get = [&](const char* key) -> std::string {
            size_t p = 0;
            return JsonFindStr(obj, key, p);
          };
          ScrapeJob nj;
          nj.kind = Widen(get("kind"));
          nj.url  = Widen(get("url"));
          nj.cid  = Widen(get("cid"));
          nj.tid  = Widen(get("tid"));
          nj.name = Widen(get("name"));
          if (!nj.kind.empty() && !nj.url.empty()) g.queue.push_back(nj);
          i = j + 1;
        }
      }
    }
  }
}

static void ScrapePump() {
  static int dumpSeq = 0;
  while (!g.queue.empty()) {
    ScrapeJob job = g.queue.front();
    g.queue.erase(g.queue.begin());

    if (job.kind == L"mhs") {
      std::string html;
      if (!WebviewFetch(job.url, html)) {
        Diag("host: fetch /mhs GAGAL (timeout/HTTP error)");
        g.scraping = false;
        Notify(L"UPI-Hub", L"Gagal mengambil dashboard SPOT. Pastikan sudah login di tab SPOT.");
        return;
      }
      Diag("host: /mhs OK, " + std::to_string(html.size()) + " byte");
      DumpHtml(std::to_string(++dumpSeq) + "-mhs.html", html);
      // cek login redirect dilakukan server
      PushScrapeResult(job, html, "");
      continue;
    }
    if (job.kind == L"course") {
      std::string html;
      if (!WebviewFetch(job.url, html)) { Diag("host: fetch course GAGAL, lewati"); continue; }
      Diag("host: course " + Narrow(job.cid) + " OK, " + std::to_string(html.size()) + " byte");
      DumpHtml(std::to_string(++dumpSeq) + "-course-" + Narrow(job.cid) + ".html", html);
      PushScrapeResult(job, html, "");
      continue;
    }
    if (job.kind == L"topic") {
      std::string thtml;
      if (!WebviewFetch(job.url, thtml)) { Diag("host: fetch topic GAGAL, lewati"); continue; }
      Diag("host: topic " + Narrow(job.cid) + "/" + Narrow(job.tid) + " OK, " +
           std::to_string(thtml.size()) + " byte");
      DumpHtml(std::to_string(++dumpSeq) + "-tugas-" + Narrow(job.cid) + "-" + Narrow(job.tid) + ".html", thtml);
      std::string mhtml;
      if (!g.background) {
        std::wstring murl = job.url;
        // /mhs/tugas/cid/tid -> /mhs/materi/cid/tid
        size_t p = murl.find(L"/mhs/tugas/");
        if (p != std::wstring::npos) {
          murl = murl.substr(0, p) + L"/mhs/materi/" + murl.substr(p + 11);
          WebviewFetch(murl, mhtml);
        }
      }
      PushScrapeResult(job, thtml, mhtml);
      continue;
    }
    if (job.kind == L"monitoring") {
      std::string html;
      if (!WebviewFetch(job.url, html)) { Diag("host: fetch monitoring GAGAL, lewati"); continue; }
      Diag("host: monitoring " + Narrow(job.cid) + " OK, " + std::to_string(html.size()) + " byte");
      DumpHtml(std::to_string(++dumpSeq) + "-monitoring-" + Narrow(job.cid) + ".html", html);
      PushScrapeResult(job, html, "");
      continue;
    }
  }
  // habis: finish
  Diag("host: antrean habis -> finish");
  long code = 0;
  std::string resp = HttpLocal(L"POST", L"/api/scrape/push",
                               "{\"kind\":\"finish\"}", Narrow(g.token), &code);
  Diag("host: finish respons: " + resp.substr(0, 160));
  g.scraping = false;

  // ambil notifikasi dari server
  std::string notes = HttpLocal(L"GET", L"/api/host/notify", "", Narrow(g.token));
  if (notes.find("Tugas Baru") != std::string::npos ||
      notes.find("Tenggat") != std::string::npos) {
    size_t p = 0;
    int count = 0;
    while (count < 3) {
      std::string title = JsonFindStr(notes, "title", p);
      if (p == std::string::npos || title.empty()) break;
      size_t bp = p;
      std::string bodyTxt = JsonFindStr(notes, "body", bp);
      Notify(Widen(title), Widen(bodyTxt));
      count++;
    }
    if (count == 3) Notify(L"UPI-Hub", L"...dan ada notifikasi lainnya");
  }
  // refresh UI dashboard tanpa menghilangkan tab aktif
  if (g.ui.webview) {
    g.ui.webview->ExecuteScript(
      L"if(window.__upihubOnSyncDone)window.__upihubOnSyncDone();else location.reload();",
      nullptr);
  }
}

// ------------------------------------------------------------------
// Auto-login scripts (port fill_script dari versi Tauri)
// ------------------------------------------------------------------
static std::wstring LoginScript(const std::wstring& user, const std::wstring& pass) {
  if (user.empty() || pass.empty()) return L"";
  std::wstring u = JsEscape(user), p = JsEscape(pass);
  return
    L"(function(){"
    L"if(window.__upihubLogin)return; window.__upihubLogin=true;"
    L"var USER='" + u + L"',PASS='" + p + L"';"
    L"var KEY='__upihub_attempts',tries=0;"
    L"function attempts(){try{return parseInt(sessionStorage.getItem(KEY)||'0',10)||0;}catch(e){return 0;}}"
    L"function bump(){try{sessionStorage.setItem(KEY,String(attempts()+1));}catch(e){}}"
    L"function reset(){try{sessionStorage.removeItem(KEY);}catch(e){}}"
    L"function fields(){"
    L" var u=document.querySelector('#username, input[name=\"username\"], input[name=\"nim\"], input[name=\"email\"]');"
    L" var p=document.querySelector('#password, input[name=\"password\"]');"
    L" return (u&&p)?[u,p]:null;}"
    L"if(!fields()&&document.readyState==='complete')reset();"
    L"if(attempts()>3)return;"
    L"function setv(el,v){"
    L" var proto=Object.getPrototypeOf(el);"
    L" var desc=Object.getOwnPropertyDescriptor(proto,'value');"
    L" if(desc&&desc.set){desc.set.call(el,v);}else{el.value=v;}"
    L" el.dispatchEvent(new Event('input',{bubbles:true}));"
    L" el.dispatchEvent(new Event('change',{bubbles:true}));}"
    L"var timer=setInterval(function(){"
    L" if(++tries>40){clearInterval(timer);return;}"
    L" var f=fields(); if(!f)return;"
    L" setv(f[0],USER); setv(f[1],PASS);"
    L" clearInterval(timer); bump();"
    L" setTimeout(function(){"
    L"  var b=document.querySelector('#kc-login, input[name=\"submit\"], form button[type=\"submit\"], form input[type=\"submit\"]');"
    L"  if(b&&!b.disabled)b.click();"
    L" },1400);"
    L"},300);"
    L"})();";
}

// Injeksi anti-tab-baru untuk portal kampus (port HACK 1 & 2 dari versi Electron)
static std::wstring LinkFixScript() {
  return
    L"(function(){"
    L"if(window.__upihubFix)return; window.__upihubFix=true;"
    L"function strip(){document.querySelectorAll('a[target=_blank]').forEach(function(a){a.removeAttribute('target');});}"
    L"function start(){strip();if(document.body)new MutationObserver(strip).observe(document.body,{childList:true,subtree:true});}"
    L"if(document.body){start();}else{document.addEventListener('DOMContentLoaded',start);}"
    L"window.open=function(u){window.location.href=u;return window;};"
    L"})();";
}

// ------------------------------------------------------------------
// Download handler
// ------------------------------------------------------------------
class DownloadStartingHandler
    : public Microsoft::WRL::RuntimeClass<Microsoft::WRL::RuntimeClassFlags<Microsoft::WRL::ClassicCom>,
                                          ICoreWebView2DownloadStartingEventHandler> {
 public:
  HRESULT STDMETHODCALLTYPE Invoke(ICoreWebView2* sender,
                                   ICoreWebView2DownloadStartingEventArgs* args) override {
    ComPtr<ICoreWebView2DownloadOperation> op;
    args->get_DownloadOperation(&op);
    if (!op) return S_OK;

    PWSTR uriRaw = nullptr;
    op->get_Uri(&uriRaw);
    std::wstring uri = uriRaw ? uriRaw : L"";
    if (uriRaw) CoTaskMemFree(uriRaw);

    // nama file dari URL
    std::wstring name = L"download";
    size_t q = uri.find(L'?');
    std::wstring path = q != std::wstring::npos ? uri.substr(0, q) : uri;
    size_t slash = path.rfind(L'/');
    if (slash != std::wstring::npos) name = path.substr(slash + 1);
    if (name.empty()) name = L"download";

    // folder Downloads
    PWSTR dlRaw = nullptr;
    SHGetKnownFolderPath(FOLDERID_Downloads, 0, nullptr, &dlRaw);
    std::wstring dir = dlRaw ? dlRaw : L"C:\\Users\\Public\\Downloads";
    if (dlRaw) CoTaskMemFree(dlRaw);

    // nama unik: file (1).ext
    std::wstring finalPath = dir + L"\\" + name;
    if (GetFileAttributesW(finalPath.c_str()) != INVALID_FILE_ATTRIBUTES) {
      std::wstring stem = name, ext;
      size_t dot = name.rfind(L'.');
      if (dot != std::wstring::npos) { stem = name.substr(0, dot); ext = name.substr(dot); }
      for (int i = 1; i < 10000; ++i) {
        finalPath = dir + L"\\" + stem + L" (" + std::to_wstring(i) + L")" + ext;
        if (GetFileAttributesW(finalPath.c_str()) == INVALID_FILE_ATTRIBUTES) break;
      }
    }
    args->put_ResultFilePath(finalPath.c_str());
    args->put_Handled(TRUE);

    g.dl.name = name;
    g.dl.path = finalPath;
    g.dl.op = op;

    // toast progres sederhana: notifikasi saat selesai
    auto finished = Callback<ICoreWebView2StateChangedEventHandler>(
      [](ICoreWebView2DownloadOperation* d, IUnknown* a) -> HRESULT {
        // Event args kosong untuk StateChanged; baca state langsung dari operasi.
        COREWEBVIEW2_DOWNLOAD_STATE state = COREWEBVIEW2_DOWNLOAD_STATE_IN_PROGRESS;
        if (SUCCEEDED(d->get_State(&state))) {
          if (state == COREWEBVIEW2_DOWNLOAD_STATE_COMPLETED) {
            Notify(L"Unduhan selesai", g.dl.name + L" - folder Downloads");
          } else if (state == COREWEBVIEW2_DOWNLOAD_STATE_INTERRUPTED) {
            Notify(L"Unduhan gagal", g.dl.name);
          }
        }
        return S_OK;
      });
    op->add_StateChanged(finished.Get(), nullptr);
    return S_OK;
  }
};

// ------------------------------------------------------------------
// Portal management
// ------------------------------------------------------------------
static void ShowPortal(const wchar_t* label) {
  Portal* portals[] = { &g.ui, &g.siak, &g.spot };
  for (auto* p : portals) {
    bool want = wcscmp(p->label.c_str(), label) == 0;
    if (want) g.active = p;
    if (p->controller && want != p->visible) {
      if (want) p->controller->put_IsVisible(TRUE);
      else p->controller->put_IsVisible(FALSE);
      p->visible = want;
    }
  }
  g.activeLabel = label;
  if (g.hwnd) {
    RECT rail = { 0, 0, kSidebar, 2000 };
    InvalidateRect(g.hwnd, &rail, FALSE);
  }
  const wchar_t* title = L"UPI-Hub · Asisten Akademik";
  if (!wcscmp(label, L"siak")) title = L"UPI-Hub · Portal SIAK";
  else if (!wcscmp(label, L"spot")) title = L"UPI-Hub · Portal SPOT";
  SetWindowTextW(g.hwnd, title);
}

static void LayoutWebviews() {
  RECT rc;
  GetClientRect(g.hwnd, &rc);
  int w = rc.right - kSidebar, h = rc.bottom;
  Portal* portals[] = { &g.ui, &g.siak, &g.spot };
  for (auto* p : portals) {
    if (p->controller) {
      p->controller->put_Bounds({ kSidebar, 0, kSidebar + w, h });
    }
  }
}

// Ambil kredensial dari server Python: GET /api/credentials -> {"ok":true,"data":"nim\npassword"}
static bool FetchCredentials(std::wstring& nim, std::wstring& pw) {
  nim.clear(); pw.clear();
  std::string resp = HttpLocal(L"GET", L"/api/credentials", "", Narrow(g.token));
  size_t p = resp.find("\"data\":");
  if (p == std::string::npos) return false;
  p += 7;
  while (p < resp.size() && resp[p] == ' ') p++;
  if (p >= resp.size() || resp[p] != '"') return false;
  p++;
  std::string raw;
  for (; p < resp.size(); ++p) {
    if (resp[p] == '"' ) break;
    if (resp[p] == '\\' && p + 1 < resp.size()) {
      char n = resp[++p];
      if (n == 'n') raw += '\n';
      else if (n == 'r') raw += '\r';
      else if (n == 't') raw += '\t';
      else raw += n;
    } else {
      raw += resp[p];
    }
  }
  size_t nl = raw.find('\n');
  if (nl == std::string::npos) return false;
  nim = Widen(raw.substr(0, nl));
  pw  = Widen(raw.substr(nl + 1));
  return !nim.empty() && !pw.empty();
}

static void ApplyLoginScript(Portal* p, const std::wstring& nim, const std::wstring& pw) {
  if (!p || !p->webview) return;
  if (!p->loginScriptId.empty()) {
    p->webview->RemoveScriptToExecuteOnDocumentCreated(p->loginScriptId.c_str());
    p->loginScriptId.clear();
  }
  std::wstring login = LoginScript(nim, pw);
  if (login.empty()) return;
  p->webview->AddScriptToExecuteOnDocumentCreated(login.c_str(),
    Callback<ICoreWebView2AddScriptToExecuteOnDocumentCreatedCompletedHandler>(
      [p](HRESULT hr, LPCWSTR id) -> HRESULT {
        if (SUCCEEDED(hr) && id) p->loginScriptId = id;
        return S_OK;
      }).Get());
  // Jika portal sudah terbuka di halaman login, jalankan ulang sekarang
  std::wstring immediate = L"window.__upihubLogin=false;" + login;
  p->webview->ExecuteScript(immediate.c_str(), nullptr);
}

static void RefreshLoginScripts() {
  std::wstring nim, pw;
  FetchCredentials(nim, pw);
  ApplyLoginScript(&g.siak, nim, pw);
  ApplyLoginScript(&g.spot, nim, pw);
}

// ------------------------------------------------------------------
// WebView2 environment & controllers
// ------------------------------------------------------------------
class EnvCompleted
    : public Microsoft::WRL::RuntimeClass<Microsoft::WRL::RuntimeClassFlags<Microsoft::WRL::ClassicCom>,
                                          ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler> {
 public:
  HRESULT STDMETHODCALLTYPE Invoke(HRESULT hr, ICoreWebView2Environment* env) override {
    if (FAILED(hr) || !env) {
      MessageBoxW(g.hwnd,
        L"Gagal membuat WebView2 environment.\n\n"
        L"Pastikan 'WebView2 Runtime' terpasang (bawaan Windows 10/11).\n"
        L"Unduh: https://developer.microsoft.com/microsoft-edge/webview2/",
        L"UPI-Hub", MB_OK | MB_ICONERROR);
      PostQuitMessage(1);
      return hr;
    }
    g.env = env;
    CreatePortal(&g.ui, L"ui", kDashURL);
    CreatePortal(&g.siak, L"siak", kSIAK);
    CreatePortal(&g.spot, L"spot", kSPOT);
    return S_OK;
  }
  static HRESULT CreatePortal(Portal* p, const wchar_t* label, const wchar_t* url) {
    return g.env->CreateCoreWebView2Controller(g.hwnd,
      Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>(
        [p, label, url](HRESULT hr, ICoreWebView2Controller* ctrl) -> HRESULT {
          if (FAILED(hr) || !ctrl) return hr;
          p->controller = ctrl;
          p->label = label;
          ctrl->get_CoreWebView2(&p->webview);
          ConfigurePortal(p, url);
          // Baru setelah semua handler terpasang, arahkan webview ke URL-nya.
          p->webview->Navigate(url);
          if (wcscmp(label, L"ui") != 0) {
            ctrl->put_IsVisible(FALSE);  // sembunyikan sampai dipilih
            p->visible = false;
          } else {
            p->visible = true;
            g.active = p;
          }
          LayoutWebviews();
          return S_OK;
        }).Get());
  }
  static void ConfigurePortal(Portal* p, const wchar_t* url) {
    ComPtr<ICoreWebView2Settings> settings;
    if (SUCCEEDED(p->webview->get_Settings(&settings)) && settings) {
      settings->put_IsStatusBarEnabled(FALSE);
      settings->put_AreDefaultContextMenusEnabled(FALSE);
    }

    bool isCampus = wcscmp(p->label.c_str(), L"ui") != 0;

    // auto-login: script dijalankan di setiap dokumen baru
    if (isCampus) {
      std::wstring nim, pw;
      if (FetchCredentials(nim, pw)) {
        ApplyLoginScript(p, nim, pw);
      }
      p->webview->AddScriptToExecuteOnDocumentCreated(LinkFixScript().c_str(), nullptr);

      // tab baru -> tetap di webview yang sama
      p->webview->add_NewWindowRequested(
        Callback<ICoreWebView2NewWindowRequestedEventHandler>(
          [](ICoreWebView2* sender, ICoreWebView2NewWindowRequestedEventArgs* a) -> HRESULT {
            LPWSTR uri = nullptr;
            a->get_Uri(&uri);
            if (uri) {
              a->put_Handled(TRUE);
              sender->Navigate(uri);
              CoTaskMemFree(uri);
            }
            return S_OK;
          }).Get(), nullptr);

      // download -> arahkan ke Downloads + toast
      ComPtr<ICoreWebView2_4> wv4;
      if (SUCCEEDED(p->webview->QueryInterface(wv4.GetAddressOf())) && wv4) {
        wv4->add_DownloadStarting(Make<DownloadStartingHandler>().Get(), nullptr);
      }
    } else {
      // UI webview: tangkap navigasi upihub://
      p->webview->add_NavigationStarting(
        Callback<ICoreWebView2NavigationStartingEventHandler>(
          [](ICoreWebView2* sender, ICoreWebView2NavigationStartingEventArgs* a) -> HRESULT {
            LPWSTR uri = nullptr;
            a->get_Uri(&uri);
            if (!uri) return S_OK;
            std::wstring u = uri;
            CoTaskMemFree(uri);
            if (u.rfind(L"upihub://", 0) == 0) {
              a->put_Cancel(TRUE);
              HandleDeepLink(u);
            }
            return S_OK;
          }).Get(), nullptr);
    }
  }
  static void HandleDeepLink(const std::wstring& u) {
    if (u.rfind(L"upihub://open?url=", 0) == 0) {
      std::wstring url = u.substr(18);
      // URL-decode ringan
      std::wstring dec;
      for (size_t i = 0; i < url.size(); ++i) {
        if (url[i] == L'%' && i + 2 < url.size()) {
          wchar_t hex[3] = { url[i+1], url[i+2], 0 };
          dec += (wchar_t)wcstoul(hex, nullptr, 16);
          i += 2;
        } else if (url[i] == L'+') dec += L' ';
        else dec += url[i];
      }
      // buka di tab SPOT
      g.spot.webview->Navigate(dec.c_str());
      ShowPortal(L"spot");
    } else if (u == L"upihub://settings") {
      g.ui.webview->Navigate(kSetURL);
    } else if (u == L"upihub://close-settings") {
      RefreshLoginScripts();
      g.ui.webview->Navigate(kDashURL);
    } else if (u == L"upihub://sync") {
      StartScrape(false);
    }
  }
};

// ------------------------------------------------------------------
// Circular GDI+ Sidebar Rail & Window proc
// ------------------------------------------------------------------
struct RailBtn {
  int id;
  const wchar_t* label;
  const wchar_t* portal; // nullptr untuk tombol aksi
  int cx;
  int cy;
  int r;
};

static const RailBtn kRailBtns[6] = {
  { 100, L"Dash", L"ui",   38,  92, 22 },
  { 101, L"SIAK", L"siak", 38, 162, 22 },
  { 102, L"SPOT", L"spot", 38, 232, 22 },
  { 103, L"Sync", nullptr, 38, 314, 20 },
  { 104, L"Back", nullptr, 38, 378, 20 },
  { 105, L"Akun", nullptr, 38, 442, 20 },
};

static int HitTestRail(int mx, int my) {
  if (mx < 0 || mx > kSidebar) return -1;
  for (int i = 0; i < 6; ++i) {
    int dx = mx - kRailBtns[i].cx;
    int dy = my - kRailBtns[i].cy;
    int hitR = kRailBtns[i].r + 4;
    if (dx * dx + dy * dy <= hitR * hitR) return i;
    if (mx >= kRailBtns[i].cx - 26 && mx <= kRailBtns[i].cx + 26 &&
        my >= kRailBtns[i].cy + kRailBtns[i].r && my <= kRailBtns[i].cy + kRailBtns[i].r + 16) {
      return i;
    }
  }
  return -1;
}

static void DrawRailButtonIcon(Gdiplus::Graphics& gf, int idx, float cx, float cy,
                               const Gdiplus::Color& col) {
  Gdiplus::Pen pen(col, 1.8f);
  pen.SetStartCap(Gdiplus::LineCapRound);
  pen.SetEndCap(Gdiplus::LineCapRound);
  pen.SetLineJoin(Gdiplus::LineJoinRound);
  Gdiplus::SolidBrush br(col);

  switch (idx) {
    case 0: { // Dash: 2x2 grid
      gf.FillRectangle(&br, cx - 7.0f, cy - 7.0f, 5.5f, 5.5f);
      gf.FillRectangle(&br, cx + 1.5f, cy - 7.0f, 5.5f, 5.5f);
      gf.FillRectangle(&br, cx - 7.0f, cy + 1.5f, 5.5f, 5.5f);
      gf.FillRectangle(&br, cx + 1.5f, cy + 1.5f, 5.5f, 5.5f);
      break;
    }
    case 1: { // SIAK: monogram crisp SK
      Gdiplus::FontFamily ff(L"Segoe UI");
      Gdiplus::Font font(&ff, 11.5f, Gdiplus::FontStyleBold, Gdiplus::UnitPixel);
      Gdiplus::StringFormat sf;
      sf.SetAlignment(Gdiplus::StringAlignmentCenter);
      sf.SetLineAlignment(Gdiplus::StringAlignmentCenter);
      Gdiplus::RectF rf(cx - 16.0f, cy - 10.0f, 32.0f, 20.0f);
      gf.DrawString(L"SK", -1, &font, rf, &sf, &br);
      break;
    }
    case 2: { // SPOT: globe/portal circle + meridian
      gf.DrawEllipse(&pen, cx - 7.5f, cy - 7.5f, 15.0f, 15.0f);
      gf.DrawEllipse(&pen, cx - 3.5f, cy - 7.5f, 7.0f, 15.0f);
      gf.DrawLine(&pen, cx - 7.5f, cy, cx + 7.5f, cy);
      break;
    }
    case 3: { // Sync: two curved arcs
      gf.DrawArc(&pen, cx - 6.5f, cy - 6.5f, 13.0f, 13.0f, 200.0f, 130.0f);
      gf.DrawArc(&pen, cx - 6.5f, cy - 6.5f, 13.0f, 13.0f, 20.0f, 130.0f);
      gf.DrawLine(&pen, cx + 4.0f, cy - 6.5f, cx + 6.5f, cy - 2.5f);
      gf.DrawLine(&pen, cx + 6.5f, cy - 2.5f, cx + 2.5f, cy - 2.5f);
      gf.DrawLine(&pen, cx - 4.0f, cy + 6.5f, cx - 6.5f, cy + 2.5f);
      gf.DrawLine(&pen, cx - 6.5f, cy + 2.5f, cx - 2.5f, cy + 2.5f);
      break;
    }
    case 4: { // Back: chevron left
      gf.DrawLine(&pen, cx + 3.0f, cy - 6.0f, cx - 4.0f, cy);
      gf.DrawLine(&pen, cx - 4.0f, cy, cx + 3.0f, cy + 6.0f);
      break;
    }
    case 5: { // Akun: user silhouette
      gf.DrawEllipse(&pen, cx - 3.5f, cy - 7.5f, 7.0f, 7.0f);
      gf.DrawArc(&pen, cx - 7.0f, cy + 1.0f, 14.0f, 10.0f, 195.0f, 150.0f);
      break;
    }
  }
}

static void PaintRail(HWND hwnd, HDC hdc, int h) {
  if (h <= 0) return;
  HDC mem = CreateCompatibleDC(hdc);
  HBITMAP bmp = CreateCompatibleBitmap(hdc, kSidebar, h);
  HGDIOBJ oldBmp = SelectObject(mem, bmp);

  {
    Gdiplus::Graphics gf(mem);
    gf.SetSmoothingMode(Gdiplus::SmoothingModeAntiAlias);
    gf.SetTextRenderingHint(Gdiplus::TextRenderingHintClearTypeGridFit);

    Gdiplus::SolidBrush bgWhite(Gdiplus::Color(255, 255, 255, 255));
    gf.FillRectangle(&bgWhite, 0, 0, kSidebar, h);

    Gdiplus::SolidBrush brandDark(Gdiplus::Color(255, 209, 56, 27));
    gf.FillRectangle(&brandDark, 0, 0, kSidebar, 58);

    Gdiplus::SolidBrush capCircle(Gdiplus::Color(48, 255, 255, 255));
    gf.FillEllipse(&capCircle, 21.0f, 12.0f, 34.0f, 34.0f);
    Gdiplus::FontFamily ff(L"Segoe UI");
    Gdiplus::Font capFont(&ff, 11.0f, Gdiplus::FontStyleBold, Gdiplus::UnitPixel);
    Gdiplus::SolidBrush whiteBr(Gdiplus::Color(255, 255, 255, 255));
    Gdiplus::StringFormat sf;
    sf.SetAlignment(Gdiplus::StringAlignmentCenter);
    sf.SetLineAlignment(Gdiplus::StringAlignmentCenter);
    gf.DrawString(L"UPI", -1, &capFont, Gdiplus::RectF(0.0f, 12.0f, (float)kSidebar, 34.0f), &sf, &whiteBr);

    Gdiplus::Pen borderPen(Gdiplus::Color(255, 226, 232, 240), 1.0f);
    gf.DrawLine(&borderPen, 16.0f, 276.0f, (float)(kSidebar - 16), 276.0f);
    gf.DrawLine(&borderPen, (float)(kSidebar - 1), 58.0f, (float)(kSidebar - 1), (float)h);

    Gdiplus::Font lblFont(&ff, 10.5f, Gdiplus::FontStyleRegular, Gdiplus::UnitPixel);
    Gdiplus::Font lblBold(&ff, 10.5f, Gdiplus::FontStyleBold, Gdiplus::UnitPixel);

    for (int i = 0; i < 6; ++i) {
      const RailBtn& b = kRailBtns[i];
      bool isActive = (b.portal != nullptr && g.activeLabel == b.portal);
      bool isPressed = (i == g.downBtn);
      bool isHover = (i == g.hoverBtn);

      float fx = (float)(b.cx - b.r);
      float fy = (float)(b.cy - b.r);
      float fd = (float)(b.r * 2);

      if (isActive) {
        Gdiplus::SolidBrush pillBr(Gdiplus::Color(255, 240, 82, 40));
        gf.FillRectangle(&pillBr, 0.0f, (float)(b.cy - 14), 3.5f, 28.0f);
        Gdiplus::SolidBrush haloBr(Gdiplus::Color(255, 250, 211, 200));
        gf.FillEllipse(&haloBr, fx - 3.0f, fy - 3.0f, fd + 6.0f, fd + 6.0f);
        gf.FillEllipse(&pillBr, fx, fy, fd, fd);
        DrawRailButtonIcon(gf, i, (float)b.cx, (float)b.cy, Gdiplus::Color(255, 255, 255, 255));
        Gdiplus::SolidBrush txtBr(Gdiplus::Color(255, 209, 56, 27));
        gf.DrawString(b.label, -1, &lblBold,
                      Gdiplus::RectF(0.0f, (float)(b.cy + b.r + 3), (float)kSidebar, 14.0f), &sf, &txtBr);
      } else if (isPressed) {
        Gdiplus::SolidBrush pressBr(Gdiplus::Color(255, 217, 67, 28));
        gf.FillEllipse(&pressBr, fx, fy, fd, fd);
        DrawRailButtonIcon(gf, i, (float)b.cx, (float)b.cy, Gdiplus::Color(255, 255, 255, 255));
        Gdiplus::SolidBrush txtBr(Gdiplus::Color(255, 209, 56, 27));
        gf.DrawString(b.label, -1, &lblBold,
                      Gdiplus::RectF(0.0f, (float)(b.cy + b.r + 3), (float)kSidebar, 14.0f), &sf, &txtBr);
      } else if (isHover) {
        Gdiplus::SolidBrush hovBr(Gdiplus::Color(255, 255, 241, 236));
        Gdiplus::Pen hovPen(Gdiplus::Color(255, 240, 82, 40), 1.5f);
        gf.FillEllipse(&hovBr, fx, fy, fd, fd);
        gf.DrawEllipse(&hovPen, fx, fy, fd, fd);
        DrawRailButtonIcon(gf, i, (float)b.cx, (float)b.cy, Gdiplus::Color(255, 209, 56, 27));
        Gdiplus::SolidBrush txtBr(Gdiplus::Color(255, 209, 56, 27));
        gf.DrawString(b.label, -1, &lblBold,
                      Gdiplus::RectF(0.0f, (float)(b.cy + b.r + 3), (float)kSidebar, 14.0f), &sf, &txtBr);
      } else {
        Gdiplus::SolidBrush idleBr(Gdiplus::Color(255, 248, 250, 252));
        Gdiplus::Pen idlePen(Gdiplus::Color(255, 226, 232, 240), 1.0f);
        gf.FillEllipse(&idleBr, fx, fy, fd, fd);
        gf.DrawEllipse(&idlePen, fx, fy, fd, fd);
        DrawRailButtonIcon(gf, i, (float)b.cx, (float)b.cy, Gdiplus::Color(255, 71, 85, 105));
        Gdiplus::SolidBrush txtBr(Gdiplus::Color(255, 100, 116, 139));
        gf.DrawString(b.label, -1, &lblFont,
                      Gdiplus::RectF(0.0f, (float)(b.cy + b.r + 3), (float)kSidebar, 14.0f), &sf, &txtBr);
      }
    }
  }

  BitBlt(hdc, 0, 0, kSidebar, h, mem, 0, 0, SRCCOPY);
  SelectObject(mem, oldBmp);
  DeleteObject(bmp);
  DeleteDC(mem);
}

static LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
  switch (msg) {
    case WM_CREATE: {
      g.hwnd = hwnd;  // WM_CREATE berjalan DI DALAM CreateWindowExW
      return 0;
    }
    case WM_ERASEBKGND:
      return 1;
    case WM_PAINT: {
      PAINTSTRUCT ps;
      HDC hdc = BeginPaint(hwnd, &ps);
      RECT rc;
      GetClientRect(hwnd, &rc);
      PaintRail(hwnd, hdc, rc.bottom);
      EndPaint(hwnd, &ps);
      return 0;
    }
    case WM_SETCURSOR: {
      if (LOWORD(lp) == HTCLIENT && g.hoverBtn != -1) {
        SetCursor(LoadCursor(nullptr, IDC_HAND));
        return TRUE;
      }
      break;
    }
    case WM_MOUSEMOVE: {
      int mx = (short)LOWORD(lp);
      int my = (short)HIWORD(lp);
      if (!g.trackingMouse) {
        TRACKMOUSEEVENT tme = { sizeof(tme), TME_LEAVE, hwnd, 0 };
        TrackMouseEvent(&tme);
        g.trackingMouse = true;
      }
      int hit = HitTestRail(mx, my);
      if (hit != g.hoverBtn) {
        g.hoverBtn = hit;
        RECT rail = { 0, 0, kSidebar, 2000 };
        InvalidateRect(hwnd, &rail, FALSE);
      }
      return 0;
    }
    case WM_MOUSELEAVE: {
      g.trackingMouse = false;
      if (g.hoverBtn != -1 || g.downBtn != -1) {
        g.hoverBtn = -1;
        g.downBtn = -1;
        RECT rail = { 0, 0, kSidebar, 2000 };
        InvalidateRect(hwnd, &rail, FALSE);
      }
      return 0;
    }
    case WM_LBUTTONDOWN: {
      int mx = (short)LOWORD(lp);
      int my = (short)HIWORD(lp);
      int hit = HitTestRail(mx, my);
      if (hit != -1) {
        g.downBtn = hit;
        SetCapture(hwnd);
        RECT rail = { 0, 0, kSidebar, 2000 };
        InvalidateRect(hwnd, &rail, FALSE);
      }
      return 0;
    }
    case WM_LBUTTONUP: {
      int mx = (short)LOWORD(lp);
      int my = (short)HIWORD(lp);
      int wasDown = g.downBtn;
      if (wasDown != -1) {
        ReleaseCapture();
        g.downBtn = -1;
        int hit = HitTestRail(mx, my);
        RECT rail = { 0, 0, kSidebar, 2000 };
        InvalidateRect(hwnd, &rail, FALSE);
        if (hit == wasDown) {
          SendMessageW(hwnd, WM_COMMAND, (WPARAM)kRailBtns[hit].id, 0);
        }
      }
      return 0;
    }
    case WM_SIZE:
      LayoutWebviews();
      return 0;
    case WM_COMMAND: {
      int id = LOWORD(wp);
      if (id == 100) ShowPortal(L"ui");
      else if (id == 101) ShowPortal(L"siak");
      else if (id == 102) ShowPortal(L"spot");
      else if (id == 103) StartScrape(false);
      else if (id == 104) {
        if (g.active && g.active->webview) g.active->webview->ExecuteScript(L"history.back();", nullptr);
      }
      else if (id == 105) { g.ui.webview->Navigate(kSetURL); ShowPortal(L"ui"); }
      return 0;
    }
    case WM_TIMER: {
      if (wp == kSyncPollTimerId) {
        // UI menekan "Sinkron SPOT" -> server set flag ui_sync_requested
        if (STATE_UI_SYNC_REQUESTED()) {
          KillTimer(g.hwnd, kSyncPollTimerId);   // hindari re-entry
          SetTimer(g.hwnd, kSyncPollTimerId, 3000, nullptr);
          StartScrape(false);
        }
        if (STATE_UI_SIAK_SYNC_REQUESTED()) {
          SyncSiakSchedule();
        }
      } else if (wp == kBgTimerId) {
        BackgroundCheckNow();
      }
      return 0;
    }
    case WM_HOTKEY: {
      if (wp == kCmdHotkeyId) {
        ShowWindow(hwnd, SW_SHOW);
        SetForegroundWindow(hwnd);
        ShowPortal(L"ui");
        if (g.ui.webview) {
          g.ui.webview->ExecuteScript(L"if(window.openCommandPalette) window.openCommandPalette();", nullptr);
        }
      }
      return 0;
    }
    case WM_USER + 1: {  // tray icon
      if (lp == WM_LBUTTONUP) {
        ShowWindow(hwnd, SW_SHOW);
        SetForegroundWindow(hwnd);
      } else if (lp == WM_RBUTTONUP) {
        HMENU menu = CreatePopupMenu();
        AppendMenuW(menu, MF_STRING, 1, L"Buka UPI-Hub");
        AppendMenuW(menu, MF_STRING, 2, L"Cek Tugas Sekarang");
        AppendMenuW(menu, MF_SEPARATOR, 0, nullptr);
        AppendMenuW(menu, MF_STRING, 3, L"Keluar");
        POINT pt;
        GetCursorPos(&pt);
        SetForegroundWindow(hwnd);
        int sel = TrackPopupMenu(menu, TPM_RETURNCMD, pt.x, pt.y, 0, hwnd, nullptr);
        DestroyMenu(menu);
        if (sel == 1) { ShowWindow(hwnd, SW_SHOW); SetForegroundWindow(hwnd); }
        else if (sel == 2) StartScrape(false);
        else if (sel == 3) { g.quitting = true; DestroyWindow(hwnd); }
      }
      return 0;
    }
    case WM_CLOSE:
      if (!g.quitting) {
        // sembunyikan ke tray, background tetap jalan (notif tenggat)
        ShowWindow(hwnd, SW_HIDE);
        return 0;
      }
      DestroyWindow(hwnd);
      return 0;
    case WM_DESTROY:
      UnregisterHotKey(hwnd, kCmdHotkeyId);
      TrayRemove();
      PostQuitMessage(0);
      return 0;
  }
  return DefWindowProcW(hwnd, msg, wp, lp);
}

// ------------------------------------------------------------------
// Server bootstrap: jalankan python server.py jika belum ada
// ------------------------------------------------------------------
static bool ServerAlive() {
  long code = 0;
  HttpLocal(L"GET", L"/api/health", "", "", &code);
  return code == 200;
}

static void StartServer() {
  wchar_t exePath[MAX_PATH] = {};
  GetModuleFileNameW(nullptr, exePath, MAX_PATH);
  std::wstring dir = exePath;
  size_t s = dir.rfind(L'\\');
  if (s != std::wstring::npos) dir = dir.substr(0, s);
  std::wstring script = dir + L"\\server.py";

  SHELLEXECUTEINFOW si = {};
  si.cbSize = sizeof(si);
  si.lpVerb = L"open";
  si.lpFile = L"pythonw.exe";
  si.lpParameters = script.c_str();
  si.lpDirectory = dir.c_str();
  si.nShow = SW_HIDE;
  si.fMask = SEE_MASK_NOASYNC | SEE_MASK_NOCLOSEPROCESS;
  if (!ShellExecuteExW(&si)) return;
  if (si.hProcess) {
    WaitForSingleObject(si.hProcess, 1500);
    // pythonw tetap jalan -> jangan close handle jika masih aktif
    DWORD exitCode = 0;
    if (GetExitCodeProcess(si.hProcess, &exitCode) && exitCode == STILL_ACTIVE) {
      // biarkan; server jalan
    }
    CloseHandle(si.hProcess);
  }
  // tunggu server siap (maks 10s)
  for (int i = 0; i < 50; ++i) {
    if (ServerAlive()) { g.serverUp = true; return; }
    Sleep(200);
  }
  g.serverUp = false;
}

// ------------------------------------------------------------------
// Background checker (tiap 45 menit) — SetTimer di UI thread.
// DULU: std::thread yang manggil ExecuteScript -> WebView2 wajib di
// UI thread, crash acak. Sekarang aman: timer jalan di message loop.
// ------------------------------------------------------------------
static void BackgroundCheckNow() {
  // hanya scrape kalau sesi SPOT sudah login (server tidak mati & webview siap)
  if (!g.spot.webview || !g.serverUp || g.scraping) return;
  StartScrape(true);
}

// UI menekan "Sinkron SPOT"? Server menyimpan flag ui_sync_requested saat
// UI POST /api/host/scrape; host poll dan CONSUME flag via endpoint check.
static bool STATE_UI_SYNC_REQUESTED() {
  if (!g.serverUp) return false;
  std::string resp = HttpLocal(L"GET", L"/api/host/sync-flag", "", Narrow(g.token));
  return JsonHasTrue(resp, "requested");
}

static bool STATE_UI_SIAK_SYNC_REQUESTED() {
  if (!g.serverUp) return false;
  std::string resp = HttpLocal(L"GET", L"/api/host/siak-sync-flag", "", Narrow(g.token));
  return JsonHasTrue(resp, "requested");
}

static void SyncSiakSchedule() {
  if (!g.siak.webview || !g.serverUp) {
    Notify(L"UPI-Hub · SIAK", L"Buka dan login ke tab SIAK terlebih dahulu.");
    return;
  }

  std::wstring kick =
    L"(function(){"
    L"window.__upihubSiakRes=null;"
    L"function b64(s){var e=new TextEncoder().encode(s);var r='';"
    L"for(var i=0;i<e.length;i++)r+=String.fromCharCode(e[i]);return btoa(r);}"
    L"var href=location.href||'';"
    L"if(/sso\\.upi\\.edu|periksa\\.upi\\.edu|keycloak|\\/cas\\/login/i.test(href)){"
    L"window.__upihubSiakRes=JSON.stringify({url:href,pages_b64:[],not_logged_in:true});"
    L"return 'ok';}"
    L"var pages=[];"
    L"if(/jadwal_kuliah/i.test(href)){"
    L"try{pages.push(b64(document.documentElement.outerHTML));}catch(e){}"
    L"try{var ifs=document.querySelectorAll('iframe');"
    L"for(var i=0;i<ifs.length;i++){try{if(ifs[i].contentDocument&&ifs[i].contentDocument.documentElement)"
    L"pages.push(b64(ifs[i].contentDocument.documentElement.outerHTML));}catch(e){}}}catch(e){}"
    L"window.__upihubSiakRes=JSON.stringify({url:href,pages_b64:pages});"
    L"return 'ok';}"
    L"var targetUrl='';"
    L"try{var as=document.querySelectorAll('a[href]');"
    L"for(var i=0;i<as.length;i++){"
    L"var h=as[i].href||'';"
    L"if(!h||h.indexOf(location.origin)!==0)continue;"
    L"if(/jadwal_kuliah/i.test(h)&&!/sidang|irs|krs/i.test(h)){targetUrl=h;break;}"
    L"}}catch(e){}"
    L"if(!targetUrl)targetUrl=location.origin+'/perkuliahan/jadwal_kuliah';"
    L"fetch(targetUrl,{credentials:'include'}).then(function(r){return r.ok?r.text():'';}).then(function(html){"
    L"if(html)pages.push(b64(html));"
    L"window.__upihubSiakRes=JSON.stringify({url:targetUrl,pages_b64:pages});"
    L"}).catch(function(){"
    L"window.__upihubSiakRes=JSON.stringify({url:targetUrl,pages_b64:pages});"
    L"});"
    L"return 'ok';})()";

  std::wstring ack;
  if (!EvalJsSync(g.siak.webview.Get(), kick, ack, 5000)) {
    Notify(L"UPI-Hub · SIAK", L"Gagal membaca halaman SIAK. Pastikan halaman jadwal sudah termuat.");
    return;
  }

  DWORD start = GetTickCount();
  std::wstring payloadW;
  while (GetTickCount() - start < 15000) {
    MSG msg;
    while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
      TranslateMessage(&msg);
      DispatchMessageW(&msg);
    }
    std::wstring raw;
    if (EvalJsSync(g.siak.webview.Get(), L"window.__upihubSiakRes||''", raw, 3000)) {
      std::wstring val = UnquoteJsString(raw);
      if (!val.empty()) { payloadW = val; break; }
    }
    Sleep(30);
  }

  if (payloadW.empty()) {
    Notify(L"UPI-Hub · SIAK", L"Timeout membaca halaman SIAK.");
    return;
  }

  std::string body = Narrow(payloadW);
  long code = 0;
  std::string resp = HttpLocal(L"POST", L"/api/siak/push", body, Narrow(g.token), &code);
  if (code == 200) {
    size_t pos = 0;
    std::string msg = JsonFindStr(resp, "msg", pos);
    Notify(L"UPI-Hub · SIAK", msg.empty() ? L"Sinkronisasi jadwal SIAK selesai." : Widen(msg));
  } else {
    Notify(L"UPI-Hub · SIAK", L"Sinkronisasi jadwal SIAK gagal.");
  }
  if (g.ui.webview) {
    g.ui.webview->ExecuteScript(L"if(window.__upihubOnSiakDone) window.__upihubOnSiakDone();", nullptr);
  }
}

// ------------------------------------------------------------------
// WinMain
// ------------------------------------------------------------------
int WINAPI wWinMain(HINSTANCE inst, HINSTANCE, PWSTR, int show) {
  SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
  CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);

  ULONG_PTR gdiToken = 0;
  Gdiplus::GdiplusStartupInput gdiInput;
  Gdiplus::GdiplusStartup(&gdiToken, &gdiInput, nullptr);

  g.icon = (HICON)LoadImageW(nullptr, L"icon.ico", IMAGE_ICON, 0, 0,
                             LR_LOADFROMFILE | LR_DEFAULTSIZE);

  WNDCLASSW wc = {};
  wc.style = CS_HREDRAW | CS_VREDRAW;
  wc.lpfnWndProc = WndProc;
  wc.hInstance = inst;
  wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
  wc.hbrBackground = nullptr;
  wc.lpszClassName = L"UpiHubV2";
  wc.hIcon = g.icon;
  RegisterClassW(&wc);

  // Isi g.hwnd SEBELUM CreateWindowExW: WM_CREATE (pembuat tombol sidebar)
  // berjalan di dalam CreateWindowExW, jadi handler butuh hwnd yang valid.
  HWND pre = CreateWindowExW(0, L"STATIC", nullptr, 0, 0, 0, 0, 0,
                             nullptr, nullptr, inst, nullptr);
  DestroyWindow(pre);

  g.hwnd = CreateWindowExW(0, wc.lpszClassName, L"UPI-Hub",
                           WS_OVERLAPPEDWINDOW, CW_USEDEFAULT, CW_USEDEFAULT,
                           1280, 800, nullptr, nullptr, inst, nullptr);
  ShowWindow(g.hwnd, show);

  // 1. server Python
  if (!ServerAlive()) StartServer();
  else g.serverUp = true;
  {
    std::string t = ReadToken();
    g.token = Widen(t);
  }

  TrayInit(g.hwnd);
  if (!g.serverUp) {
    Notify(L"UPI-Hub", L"Server Python tidak merespons - fitur dashboard terbatas.");
  }

  // 2. WebView2
  wchar_t exePath[MAX_PATH] = {};
  GetModuleFileNameW(nullptr, exePath, MAX_PATH);
  std::wstring exeDir = exePath;
  size_t s = exeDir.rfind(L'\\');
  if (s != std::wstring::npos) exeDir = exeDir.substr(0, s);
  std::wstring dataDir = exeDir + L"\\webview2-data";

  HRESULT hr = CreateCoreWebView2EnvironmentWithOptions(
      nullptr, dataDir.c_str(), nullptr, Make<EnvCompleted>().Get());
  if (FAILED(hr)) {
    MessageBoxW(g.hwnd,
      L"WebView2 Runtime tidak ditemukan.\nIni bawaan Windows 10/11 - coba:\n"
      L"https://developer.microsoft.com/microsoft-edge/webview2/",
      L"UPI-Hub", MB_OK | MB_ICONERROR);
    PostQuitMessage(1);
  }

  // 3. background checker — SetTimer di UI thread (thread terpisah
  //    tidak boleh menyentuh WebView2 -> itu penyebab crash sebelumnya).
  //    Timer sync-poll: UI bisa memicu sinkron via /api/host/scrape.
  SetTimer(g.hwnd, kSyncPollTimerId, 3000, nullptr);       // poll tiap 3 dtk
  SetTimer(g.hwnd, kBgTimerId, 45 * 60 * 1000, nullptr);   // cek tiap 45 mnt
  RegisterHotKey(g.hwnd, kCmdHotkeyId, MOD_ALT, 'U');      // Alt+U -> Command Palette

  MSG msg;
  while (GetMessageW(&msg, nullptr, 0, 0)) {
    TranslateMessage(&msg);
    DispatchMessageW(&msg);
  }
  g.quitting = true;
  Gdiplus::GdiplusShutdown(gdiToken);
  CoUninitialize();
  return 0;
}
