# Quptan speech helper (Windows built-in, offline). Reads commands on stdin, writes JSON lines on stdout.
#   WAKE ON | WAKE OFF          continuous listening for "Quptan ..." phrases on the default microphone
#   FILE <path-to-wav>          dictation from a recorded WAV file
#   QUIT
param([string]$Culture = 'en-US')
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$cs = @"
using System;
using System.Globalization;
using System.Speech.Recognition;
using System.Text;
public static class QuptanListener {
    static SpeechRecognitionEngine wake;
    static string culture;
    static object outLock = new object();
    static string Esc(string s) {
        var sb = new StringBuilder();
        foreach (char c in s ?? "") {
            if (c == '"' || c == '\\') { sb.Append('\\').Append(c); }
            else if (c < ' ') { sb.Append(' '); }
            else sb.Append(c);
        }
        return sb.ToString();
    }
    static void Emit(string type, string text, float conf) {
        lock (outLock) {
            Console.Out.WriteLine("{\"type\":\"" + type + "\",\"text\":\"" + Esc(text) + "\",\"conf\":" + conf.ToString("0.00", CultureInfo.InvariantCulture) + "}");
            Console.Out.Flush();
        }
    }
    static Grammar WakeGrammar() {
        var name = new Choices(new string[] { "quptan", "kaptan", "captain", "qubtan" });
        var cmds = new Choices(new string[] { "hide", "go away", "come back", "come here", "move here", "let's talk", "listen", "show yourself", "stop", "wake up", "go to sleep" });
        var withCmd = new GrammarBuilder();
        withCmd.Append(new Choices(new string[] { "hey", "okay", "hi", "ya" }), 0, 1);
        withCmd.Append(name);
        withCmd.Append(cmds, 0, 1);
        return new Grammar(withCmd);
    }
    public static void Run(string cult) {
        culture = cult;
        Emit("ready", "", 1f);
        string line;
        while ((line = Console.In.ReadLine()) != null) {
            line = line.Trim();
            try {
                if (line == "WAKE ON") StartWake();
                else if (line == "WAKE OFF") StopWake();
                else if (line.StartsWith("FILE ")) Dictate(line.Substring(5));
                else if (line == "QUIT") break;
            } catch (Exception e) { Emit("error", e.Message, 0f); }
        }
        StopWake();
    }
    static void StartWake() {
        if (wake != null) return;
        wake = new SpeechRecognitionEngine(new CultureInfo(culture));
        wake.LoadGrammar(WakeGrammar());
        wake.SetInputToDefaultAudioDevice();
        wake.SpeechRecognized += (s, e) => { if (e.Result.Confidence >= 0.55f) Emit("wake", e.Result.Text, e.Result.Confidence); };
        wake.RecognizeAsync(RecognizeMode.Multiple);
        Emit("wake_on", "", 1f);
    }
    static void StopWake() {
        if (wake == null) return;
        try { wake.RecognizeAsyncCancel(); wake.Dispose(); } catch { }
        wake = null;
        Emit("wake_off", "", 1f);
    }
    static void Dictate(string path) {
        using (var r = new SpeechRecognitionEngine(new CultureInfo(culture))) {
            r.LoadGrammar(new DictationGrammar());
            r.SetInputToWaveFile(path);
            var sb = new StringBuilder(); float conf = 0f; int n = 0;
            while (true) {
                RecognitionResult res;
                try { res = r.Recognize(); } catch { break; }
                if (res == null) break;
                sb.Append(res.Text).Append(' '); conf += res.Confidence; n++;
            }
            Emit("text", sb.ToString().Trim(), n > 0 ? conf / n : 0f);
        }
    }
}
"@
Add-Type -TypeDefinition $cs -ReferencedAssemblies System.Speech
[Console]::InputEncoding = [Text.Encoding]::UTF8
[Console]::OutputEncoding = [Text.Encoding]::UTF8
[QuptanListener]::Run($Culture)
