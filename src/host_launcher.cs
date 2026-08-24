// ============================================================================
// Qoder Browser Connector Native Host Launcher (C#)
// 作用：作为 native messaging host 的可执行入口。
//       Chromium 的 native messaging 用 CreateProcess 直接启动 manifest 的
//       "path"，无法执行 .cmd 批处理（报 "Error when communicating..."）。
//       本程序是独立的 .exe，内嵌 aicoding-host.cjs 的协议逻辑：
//         读 stdin（4 字节长度 + JSON）→ 读 ~/.aicoding/browser-connector/clients/*.json
//         → 校验（30s 过期 / pid 存活）→ 写 stdout 返回 relayClientsChanged
// 依赖：.NET Framework 4.x（Windows 自带，用 csc.exe 编译，无需安装任何东西）
// 编译：见 scripts/build_launcher.py（自动定位 csc.exe）
// 兼容：路径全部基于 %USERPROFILE% 与 %APPDATA%，无硬编码，可移植。
// ============================================================================
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;

class QoderNativeHost
{
    static string ClientsDir = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
        ".aicoding", "browser-connector", "clients");
    static readonly long StaleAfterMs = 30000;
    static readonly long FutureToleranceMs = 5000;

    static void WriteMessage(Dictionary<string, object> message)
    {
        var body = Encoding.UTF8.GetBytes(Json(message));
        var header = BitConverter.GetBytes((uint)body.Length);
        var stdout = Console.OpenStandardOutput();
        stdout.Write(header, 0, 4);
        stdout.Write(body, 0, body.Length);
        stdout.Flush();
    }

    static string Json(Dictionary<string, object> m)
    {
        var sb = new StringBuilder("{");
        bool first = true;
        foreach (var kv in m)
        {
            if (!first) sb.Append(",");
            first = false;
            sb.Append('"').Append(kv.Key).Append("\":");
            if (kv.Value is string) sb.Append('"').Append(Esc(kv.Value.ToString())).Append('"');
            else if (kv.Value is bool) sb.Append((bool)kv.Value ? "true" : "false");
            else if (kv.Value == null) sb.Append("null");
            else if (kv.Value is System.Collections.IEnumerable && !(kv.Value is string))
            {
                sb.Append('[');
                bool f2 = true;
                foreach (var it in (System.Collections.IEnumerable)kv.Value)
                {
                    if (!f2) sb.Append(",");
                    f2 = false;
                    if (it is Dictionary<string, object>) sb.Append(Json((Dictionary<string, object>)it));
                    else if (it == null) sb.Append("null");
                    else sb.Append('"').Append(Esc(it.ToString())).Append('"');
                }
                sb.Append(']');
            }
            else sb.Append(kv.Value);
        }
        sb.Append('}');
        return sb.ToString();
    }

    static string Esc(string s)
    {
        return s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\n", "\\n").Replace("\r", "\\r");
    }

    static bool IsAlive(int pid)
    {
        try { using (var p = Process.GetProcessById(pid)) { return p != null; } }
        catch { return false; }
    }

    static List<Dictionary<string, object>> ReadClients()
    {
        var result = new List<Dictionary<string, object>>();
        if (!Directory.Exists(ClientsDir)) return result;
        long now = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        foreach (var file in Directory.GetFiles(ClientsDir, "*.json"))
        {
            try
            {
                var c = JsonMini.ParseObject(File.ReadAllText(file));
                if (c == null) { TryDelete(file); continue; }
                object idObj, portObj, pidObj, tsObj;
                if (!c.TryGetValue("id", out idObj) || idObj == null ||
                    !c.TryGetValue("port", out portObj) || !IsInt(portObj) ||
                    !c.TryGetValue("pid", out pidObj) || !IsInt(pidObj) ||
                    !c.TryGetValue("timestamp", out tsObj) || !IsLong(tsObj))
                { TryDelete(file); continue; }
                long ts = Convert.ToInt64(tsObj);
                int pid = Convert.ToInt32(pidObj);
                long age = now - ts;
                if (age > StaleAfterMs || age < -FutureToleranceMs || !IsAlive(pid))
                { TryDelete(file); continue; }
                result.Add(c);
            }
            catch { TryDelete(file); }
        }
        return result.OrderByDescending(c => Convert.ToInt64(c["timestamp"]))
                     .ThenBy(c => c["id"].ToString()).ToList();
    }

    static bool IsInt(object o) { int x; return o is long || o is int || int.TryParse(o.ToString(), out x); }
    static bool IsLong(object o) { long x; return o is long || long.TryParse(o.ToString(), out x); }

    static void TryDelete(string file) { try { File.Delete(file); } catch { } }

    static void Publish(string reason, bool force)
    {
        var clients = ReadClients();
        var msg = new Dictionary<string, object> {
            { "type", "relayClientsChanged" },
            { "protocolVersion", 2 },
            { "reason", clients.Count > 0 ? reason : "removed" },
            { "clients", clients }
        };
        if (clients.Count == 0) msg["error"] = "not_running";
        WriteMessage(msg);
    }

    static void HandleMessage(Dictionary<string, object> message)
    {
        object typeObj, verObj;
        if (message != null && message.TryGetValue("type", out typeObj) &&
            typeObj != null && typeObj.ToString() == "watchRelayClients" &&
            message.TryGetValue("protocolVersion", out verObj) &&
            Convert.ToInt32(verObj) == 2)
        {
            Publish("initial", true);
            return;
        }
        var clients = ReadClients();
        if (clients.Count > 0)
        {
            var c = clients[0];
            WriteMessage(new Dictionary<string, object> {
                { "clients", clients },
                { "port", c["port"] },
                { "pid", c["pid"] },
                { "timestamp", c["timestamp"] }
            });
        }
        else WriteMessage(new Dictionary<string, object> { { "error", "not_running" }, { "clients", new List<object>() } });
    }

    static int Main()
    {
        var stdin = Console.OpenStandardInput();
        var buffer = new List<byte>();
        var buf = new byte[4096];
        bool watching = false;
        var timer = new System.Threading.Timer(_ => { if (watching) { try { Publish("changed", false); } catch { } } }, null, Timeout.Infinite, 1000);

        while (true)
        {
            int n = stdin.Read(buf, 0, buf.Length);
            if (n <= 0) break;
            for (int i = 0; i < n; i++) buffer.Add(buf[i]);
            while (buffer.Count >= 4)
            {
                int len = BitConverter.ToInt32(buffer.ToArray(), 0);
                if (len <= 0 || len > 1024 * 1024) return 1;
                if (buffer.Count < len + 4) break;
                var body = buffer.GetRange(4, len).ToArray();
                buffer.RemoveRange(0, len + 4);
                try
                {
                    var msg = JsonMini.ParseObject(Encoding.UTF8.GetString(body));
                    if (msg != null && msg.ContainsKey("type") && msg["type"] != null &&
                        msg["type"].ToString() == "watchRelayClients") watching = true;
                    HandleMessage(msg);
                }
                catch { WriteMessage(new Dictionary<string, object> { { "error", "invalid_request" }, { "clients", new List<object>() } }); }
            }
        }
        timer.Dispose();
        Console.OpenStandardOutput().Flush();
        return 0;
    }
}

// 极简 JSON 解析器（扁平对象/数组）
class JsonMini
{
    public static Dictionary<string, object> ParseObject(string s)
    {
        int pos = 0;
        return ParseValue(s, ref pos) as Dictionary<string, object>;
    }

    static object ParseValue(string s, ref int pos)
    {
        SkipWs(s, ref pos);
        if (pos >= s.Length) return null;
        char c = s[pos];
        if (c == '{') return ParseObj(s, ref pos);
        if (c == '[') return ParseArr(s, ref pos);
        if (c == '"') return ParseStr(s, ref pos);
        return ParseNumOrLit(s, ref pos);
    }

    static void SkipWs(string s, ref int pos) { while (pos < s.Length && char.IsWhiteSpace(s[pos])) pos++; }

    static Dictionary<string, object> ParseObj(string s, ref int pos)
    {
        var d = new Dictionary<string, object>();
        pos++;
        SkipWs(s, ref pos);
        if (pos < s.Length && s[pos] == '}') { pos++; return d; }
        while (pos < s.Length)
        {
            SkipWs(s, ref pos);
            string key = ParseStr(s, ref pos);
            SkipWs(s, ref pos);
            if (pos < s.Length && s[pos] == ':') pos++;
            object val = ParseValue(s, ref pos);
            d[key] = val;
            SkipWs(s, ref pos);
            if (pos < s.Length && s[pos] == ',') { pos++; continue; }
            if (pos < s.Length && s[pos] == '}') { pos++; break; }
        }
        return d;
    }

    static List<object> ParseArr(string s, ref int pos)
    {
        var list = new List<object>();
        pos++;
        SkipWs(s, ref pos);
        if (pos < s.Length && s[pos] == ']') { pos++; return list; }
        while (pos < s.Length)
        {
            object v = ParseValue(s, ref pos);
            list.Add(v);
            SkipWs(s, ref pos);
            if (pos < s.Length && s[pos] == ',') { pos++; continue; }
            if (pos < s.Length && s[pos] == ']') { pos++; break; }
        }
        return list;
    }

    static string ParseStr(string s, ref int pos)
    {
        pos++;
        var sb = new StringBuilder();
        while (pos < s.Length)
        {
            char c = s[pos++];
            if (c == '\\' && pos < s.Length) { char e = s[pos++]; sb.Append(e == 'n' ? '\n' : e == 't' ? '\t' : e); }
            else if (c == '"') break;
            else sb.Append(c);
        }
        return sb.ToString();
    }

    static object ParseNumOrLit(string s, ref int pos)
    {
        int start = pos;
        while (pos < s.Length && (char.IsDigit(s[pos]) || s[pos] == '-' || s[pos] == '.' || s[pos] == 'e' || s[pos] == 'E' || s[pos] == '+')) pos++;
        if (pos < s.Length && (s[pos] == 't' || s[pos] == 'f' || s[pos] == 'n'))
        {
            string lit = s.Substring(pos, s[pos] == 't' ? 4 : s[pos] == 'f' ? 5 : 4);
            pos += lit.Length;
            if (lit == "true") return true;
            if (lit == "false") return false;
            return null;
        }
        string num = s.Substring(start, pos - start);
        long l; if (long.TryParse(num, out l)) return l;
        double dbl; if (double.TryParse(num, out dbl)) return dbl;
        return num;
    }
}
