// PWND Offline Launcher
// Prepares the game and starts the local backend (both in pwnd-backend), shows progress until it answers,
// then launches the patched client (PWNDClient-Offline.exe).
// Build: build.bat (uses the C# compiler that ships with Windows).
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Net;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("PWND Offline Launcher")]
[assembly: System.Reflection.AssemblyProduct("PWND Offline Revival")]
[assembly: System.Reflection.AssemblyVersion("1.0.0.0")]

namespace PwndLauncher
{
    static class Program
    {
        [STAThread]
        static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new LauncherForm());
        }
    }

    class LauncherForm : Form
    {
        const string ServerUrl = "http://127.0.0.1:8099";

        // palette taken from the game's menus
        static readonly Color Pink = Color.FromArgb(232, 49, 122);
        static readonly Color Cyan = Color.FromArgb(43, 217, 197);
        static readonly Color Blue = Color.FromArgb(63, 81, 197);
        static readonly Color Night = Color.FromArgb(14, 9, 38);
        static readonly Color Purple = Color.FromArgb(48, 14, 78);

        readonly string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        // saves, settings and log live here, so a newer version of the launcher finds them (see backend/paths.py)
        readonly string dataDir = Environment.GetEnvironmentVariable("PWND_REVIVAL_DATA")
            ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PWNDRevival");
        string gameExe;
        Process server;          // only set if we started it
        Process game;

        // UI state (touched from the worker thread only through these fields)
        volatile float targetProgress;
        volatile string status = "Starting up...";
        volatile bool ready, failed, serverOnline, busy;
        float shownProgress;
        float phase;             // animation clock
        bool hoverLaunch, hoverClose, hoverMin, pressLaunch;
        Point dragStart;
        bool dragging;

        readonly System.Windows.Forms.Timer anim = new System.Windows.Forms.Timer();
        readonly Rectangle launchRect = new Rectangle(560, 412, 300, 64);
        readonly Rectangle closeRect = new Rectangle(858, 10, 30, 26);
        readonly Rectangle minRect = new Rectangle(824, 10, 30, 26);
        readonly Rectangle barRect = new Rectangle(46, 430, 470, 18);

        // match options, saved to pwnd_settings.json (read by pwnd_routes.py for every match)
        static readonly string[] DiffNames = { "EASY", "MEDIUM", "HARD", "DYNAMIC", "RANDOM", "RND/SPAWN" };
        int optDifficulty = 1;
        static readonly string[] WindowNames = { "GAME SETTING", "WINDOWED", "FULLSCREEN" };
        static readonly string[] WindowKeys = { "game", "windowed", "fullscreen" };
        static readonly string[] WindowArgs = { "", "-windowed -ResX=1280 -ResY=720", "-fullscreen" };
        bool optAllMaps, optAllModes, optUnlockAll = true, optTextures = true;
        int optWindow;
        string optName = "";   // empty: use the Steam name
        readonly Rectangle[] optRects = {
            new Rectangle(46, 314, 128, 28), new Rectangle(182, 314, 128, 28),
            new Rectangle(318, 314, 128, 28), new Rectangle(454, 314, 128, 28),
            new Rectangle(46, 348, 196, 28), new Rectangle(250, 348, 196, 28),
            new Rectangle(454, 348, 148, 28) };
        // small text buttons in the footer
        readonly Rectangle[] linkRects = { new Rectangle(330, 484, 130, 22), new Rectangle(470, 484, 90, 22) };
        static readonly string[] LinkNames = { "REPORT A PROBLEM", "UNINSTALL" };
        int hoverLink = -1;
        int hoverOpt = -1;

        // crate shop: the in-game store is locked ("coming soon") in this build, so crates are bought here
        readonly Rectangle shopRect = new Rectangle(610, 314, 250, 28);
        bool hoverShop;

        readonly Rectangle trophyRect = new Rectangle(46, 270, 206, 27);
        volatile int trophies = -1, trophiesTotal;
        bool hoverTrophies;
        volatile int walletCredits = -1, walletCrates, walletPrice = 500;
        volatile string shopMsg = "";

        static string Http(string method, string path)
        {
            try
            {
                var req = (HttpWebRequest)WebRequest.Create(ServerUrl + path);
                req.Method = method; req.Timeout = 1500; req.Proxy = null;
                if (method == "POST") req.ContentLength = 0;
                using (var resp = (HttpWebResponse)req.GetResponse())
                using (var rd = new StreamReader(resp.GetResponseStream()))
                    return rd.ReadToEnd();
            }
            catch (WebException we)
            {
                if (we.Response == null) return null;
                using (var rd = new StreamReader(we.Response.GetResponseStream())) return rd.ReadToEnd();
            }
            catch { return null; }
        }

        void ReadWallet(string json)
        {
            if (json == null) return;
            Match m;
            if ((m = Regex.Match(json, "\"credits\":\\s*(\\d+)")).Success) walletCredits = int.Parse(m.Groups[1].Value);
            if ((m = Regex.Match(json, "\"crates\":\\s*(\\d+)")).Success) walletCrates = int.Parse(m.Groups[1].Value);
            if ((m = Regex.Match(json, "\"trophiesTotal\":\\s*(\\d+)")).Success) trophiesTotal = int.Parse(m.Groups[1].Value);
            if ((m = Regex.Match(json, "\"trophies\":\\s*(\\d+)")).Success)
            {
                int now = int.Parse(m.Groups[1].Value), fresh = trophies < 0 ? 0 : now - trophies;
                trophies = now;
                if (fresh > 0 && (m = Regex.Match(json, "\"lastTrophy\":\\s*\"([^\"]*)\"")).Success)
                    status = "Trophy unlocked: " + m.Groups[1].Value + (fresh > 1 ? " (+" + (fresh - 1) + " more)" : "");
            }
            if ((m = Regex.Match(json, "\"price\":\\s*(\\d+)")).Success) walletPrice = int.Parse(m.Groups[1].Value);
        }

        void WalletLoop()
        {
            while (true)
            {
                if (serverOnline) ReadWallet(Http("GET", "/pwnd/wallet"));
                Thread.Sleep(3000);
            }
        }

        void ShowTrophies()
        {
            string json = Http("GET", "/pwnd/trophies");
            var list = new System.Collections.Generic.List<Trophy>();
            try
            {
                foreach (System.Collections.Generic.Dictionary<string, object> t in
                         (object[])new System.Web.Script.Serialization.JavaScriptSerializer().DeserializeObject(json))
                    list.Add(new Trophy { Tier = (string)t["tier"], Title = (string)t["title"], Text = (string)t["text"],
                                          Date = (string)t["date"], Have = (int)t["have"], Goal = (int)t["goal"] });
            }
            catch (Exception) { status = "The trophies could not be loaded."; return; }
            using (var room = new TrophyRoom(list)) room.ShowDialog(this);
        }

        void BuyCrate()
        {
            if (!serverOnline) return;
            new Thread(() =>
            {
                string r = Http("POST", "/pwnd/buycrate");
                ReadWallet(r);
                shopMsg = r != null && r.Contains("\"ok\": true") ? "Crate added! Open it in LOOT CRATE." : "Not enough credits.";
            }) { IsBackground = true }.Start();
        }

        public LauncherForm()
        {
            Text = "PWND Offline Launcher";
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(900, 520);
            DoubleBuffered = true;
            BackColor = Night;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            anim.Interval = 16;
            anim.Tick += delegate { Step(); };
            anim.Start();

            LoadOptions();
            Shown += delegate { new Thread(BootServer) { IsBackground = true }.Start(); };
            FormClosing += OnClosingForm;
        }

        // ------------------------------------------------------------------ backend

        void BootServer()
        {
            try
            {
                status = "Preparing game files...";
                targetProgress = 0.08f;
                string setupError = RunSetup(null);
                if (setupError != null) { Fail(setupError); return; }

                status = "Checking for a running server...";
                targetProgress = 0.40f;
                if (!OurServer())
                {
                    status = "Starting the PWND server...";
                    targetProgress = 0.50f;
                    server = StartBackend("serve --parent " + Process.GetCurrentProcess().Id);
                    var said = new StringBuilder();
                    server.OutputDataReceived += (o, e) => { if (e.Data != null) lock (said) said.AppendLine(e.Data); };
                    server.BeginOutputReadLine();

                    status = "Waiting for the server to come online...";
                    DateTime until = DateTime.Now.AddSeconds(30);
                    while (!OurServer())
                    {
                        if (server.HasExited)
                        {
                            server.WaitForExit();
                            string why; lock (said) why = said.ToString().Trim();
                            Fail(why.StartsWith("FAIL ") ? why.Substring(5) : "The server stopped while starting. Use REPORT A PROBLEM.");
                            return;
                        }
                        if (DateTime.Now > until) { Fail("The server did not answer in time."); return; }
                        targetProgress = Math.Min(0.90f, targetProgress + 0.03f);
                        Thread.Sleep(200);
                    }
                }
                serverOnline = true;
                new Thread(WalletLoop) { IsBackground = true }.Start();
                targetProgress = 1f;
                Thread.Sleep(400);
                status = "Ready to play!";
                ready = true;
            }
            catch (Exception e) { Fail(e.Message); }
        }

        static bool OurServer()
        {
            string r = Http("GET", "/pwnd/version");
            return r != null && r.Contains("pwnd-revival");
        }

        void Fail(string why) { status = why; failed = true; }

        string SettingsPath { get { return Path.Combine(dataDir, "pwnd_settings.json"); } }

        void LoadOptions()
        {
            try
            {
                if (!File.Exists(SettingsPath)) return;
                string t = File.ReadAllText(SettingsPath);
                Match m = Regex.Match(t, "\"bot_difficulty\"\\s*:\\s*(\\d)");
                if (m.Success) optDifficulty = Math.Max(0, Math.Min(5, int.Parse(m.Groups[1].Value)));
                optAllMaps = Regex.IsMatch(t, "\"quick_maps\"\\s*:\\s*\"all\"");
                optAllModes = Regex.IsMatch(t, "\"quick_modes\"\\s*:\\s*\"all\"");
                optUnlockAll = !Regex.IsMatch(t, "\"unlock_all\"\\s*:\\s*false");
                optTextures = !Regex.IsMatch(t, "\"new_textures\"\\s*:\\s*false");
                for (int i = 0; i < WindowKeys.Length; i++)
                    if (Regex.IsMatch(t, "\"window\"\\s*:\\s*\"" + WindowKeys[i] + "\"")) optWindow = i;
                Match nm = Regex.Match(t, "\"player_name\"\\s*:\\s*\"([^\"]*)\"");
                if (nm.Success) optName = CleanName(nm.Groups[1].Value);
            }
            catch { }
        }

        void SaveOptions()
        {
            try
            {
                Directory.CreateDirectory(dataDir);
                File.WriteAllText(SettingsPath, "{\n" +
                    " \"bot_difficulty\": " + optDifficulty + ",\n" +
                    " \"quick_maps\": \"" + (optAllMaps ? "all" : "finished") + "\",\n" +
                    " \"quick_modes\": \"" + (optAllModes ? "all" : "classic") + "\",\n" +
                    " \"unlock_all\": " + (optUnlockAll ? "true" : "false") + ",\n" +
                    " \"new_textures\": " + (optTextures ? "true" : "false") + ",\n" +
                    " \"player_name\": \"" + optName + "\",\n" +
                    " \"window\": \"" + WindowKeys[optWindow] + "\"\n}\n");
            }
            catch (Exception e) { status = "Could not save settings: " + e.Message; }
        }

        void ClickOption(int i)
        {
            if (i == 0) optDifficulty = (optDifficulty + 1) % 6;   // game enum: Easy, Medium, Hard, Dynamic, Random, RandomEverySpawn
            if (i == 1) optAllMaps = !optAllMaps;
            if (i == 2) optAllModes = !optAllModes;
            if (i == 3) optUnlockAll = !optUnlockAll;
            if (i == 4) optWindow = (optWindow + 1) % WindowNames.Length;
            if (i == 5) optTextures = !optTextures;
            if (i == 6 && !AskName()) return;
            SaveOptions();
        }

        // Releases ship pwnd-backend.exe; a checkout of the source runs the same code with Python.
        Process StartBackend(string args)
        {
            string exe = Path.Combine(baseDir, @"pwnd-backend\pwnd-backend.exe");
            string script = Path.Combine(baseDir, @"backend\pwnd_backend.py");
            ProcessStartInfo psi;
            if (File.Exists(exe)) psi = new ProcessStartInfo(exe, args);
            else if (File.Exists(script)) psi = new ProcessStartInfo("python", "\"" + script + "\" " + args);
            else throw new Exception("pwnd-backend is missing. Unzip the whole download, then start the launcher.");
            psi.WorkingDirectory = baseDir;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardOutput = true;
            psi.StandardOutputEncoding = Encoding.UTF8;
            try { return Process.Start(psi); }
            catch (System.ComponentModel.Win32Exception)
            {
                throw new Exception(File.Exists(exe) ? "Windows or your antivirus blocked pwnd-backend.exe."
                                                     : "Python was not found (needed when running from source).");
            }
        }

        // Runs a one-shot backend command, showing its steps as the status. Returns its result lines.
        string[] RunBackend(string args)
        {
            using (var p = StartBackend(args))
            {
                var lines = new System.Collections.Generic.List<string>();
                string line;
                while ((line = p.StandardOutput.ReadLine()) != null)
                {
                    line = line.Trim();
                    if (line.StartsWith("OK ")) status = line.Substring(3);
                    lines.Add(line);
                }
                p.WaitForExit();
                return lines.ToArray();
            }
        }

        // same rule as clean_name() in backend/routes.py
        static string CleanName(string s)
        {
            s = Regex.Replace(Regex.Replace(s, @"[^\w .-]", ""), @"\s+", " ").Trim();
            return (s.Length > 20 ? s.Substring(0, 20) : s).Trim();
        }

        // Returns true if the name changed.
        bool AskName()
        {
            using (var d = new Form())
            using (var title = new Label())
            using (var box = new TextBox())
            using (var note = new Label())
            using (var ok = new Button())
            using (var cancel = new Button())
            {
                d.Text = "Player name";
                d.FormBorderStyle = FormBorderStyle.FixedDialog;
                d.StartPosition = FormStartPosition.CenterParent;
                d.MinimizeBox = d.MaximizeBox = d.ShowInTaskbar = false;
                d.ClientSize = new Size(380, 168);
                d.BackColor = Color.FromArgb(24, 14, 52);
                d.ForeColor = Color.White;
                d.Font = new Font("Segoe UI", 13f, FontStyle.Regular, GraphicsUnit.Pixel);

                title.Text = "YOUR NAME IN THE GAME";
                title.Font = new Font("Segoe UI", 13f, FontStyle.Bold, GraphicsUnit.Pixel);
                title.ForeColor = Cyan;
                title.SetBounds(20, 16, 340, 20);

                box.Text = optName;
                box.MaxLength = 20;
                box.BackColor = Color.FromArgb(44, 28, 84);
                box.ForeColor = Color.White;
                box.BorderStyle = BorderStyle.FixedSingle;
                box.Font = new Font("Segoe UI", 18f, FontStyle.Regular, GraphicsUnit.Pixel);
                box.SetBounds(20, 42, 340, 32);

                note.Text = "Up to 20 letters, digits, spaces and _ - .  Leave it empty to use your Steam name.";
                note.ForeColor = Color.FromArgb(190, 185, 215);
                note.SetBounds(20, 80, 340, 36);

                ok.Text = "SAVE";
                ok.DialogResult = DialogResult.OK;
                ok.SetBounds(176, 124, 88, 30);
                ok.BackColor = Color.FromArgb(214, 36, 110);
                cancel.Text = "CANCEL";
                cancel.DialogResult = DialogResult.Cancel;
                cancel.SetBounds(272, 124, 88, 30);
                cancel.BackColor = Color.FromArgb(44, 28, 84);
                ok.FlatStyle = cancel.FlatStyle = FlatStyle.Flat;
                ok.FlatAppearance.BorderSize = cancel.FlatAppearance.BorderSize = 0;

                d.Controls.AddRange(new Control[] { title, box, note, ok, cancel });
                d.AcceptButton = ok;
                d.CancelButton = cancel;
                if (d.ShowDialog(this) != DialogResult.OK) return false;
                string name = CleanName(box.Text);
                if (name == optName) return false;
                optName = name;
                if (game != null && !game.HasExited) status = "The new name is used the next time you start PWND.";
                return true;
            }
        }

        static string Find(string[] lines, string kind)
        {
            foreach (string l in lines) if (l.StartsWith(kind + " ")) return l.Substring(kind.Length + 1);
            return null;
        }

        // Finds PWND and prepares it (backend/setup_game.py). Returns null on success, else a message.
        // Runs on a worker thread.
        string RunSetup(string chosenDir)
        {
            string[] r = RunBackend("setup" + (Process.GetProcessesByName("steam").Length == 0 ? " --no-steam" : "") + (chosenDir == null ? "" : " --game \"" + chosenDir.TrimEnd('\\') + "\""));
            string missing = Find(r, "NOTFOUND");
            if (missing != null)
            {
                string dir = null;
                Invoke((Action)delegate
                {
                    using (var d = new FolderBrowserDialog { ShowNewFolderButton = false,
                        Description = missing + "\n\nChoose the PWND folder (Steam: right-click PWND > Manage > Browse local files)." })
                        if (d.ShowDialog(this) == DialogResult.OK) dir = d.SelectedPath;
                });
                return dir == null ? missing : RunSetup(dir);
            }
            string fail = Find(r, "FAIL");
            if (fail != null) return fail;
            string game = Find(r, "GAME");
            if (game == null) return "Setup did not finish. Use REPORT A PROBLEM.";
            gameExe = Path.Combine(game, @"PWND\Binaries\Win64\PWNDClient-Offline.exe");
            return File.Exists(gameExe) ? null : "The offline exe is gone. Your antivirus may have removed it.";
        }

        void LaunchGame()
        {
            if (!ready || busy || (game != null && !game.HasExited)) return;
            busy = true;
            Work(delegate
            {
                // setup again, so options changed since the start (maps, textures) are applied
                string error = RunSetup(null);
                if (error != null) { status = error; return; }
                var psi = new ProcessStartInfo(gameExe, WindowArgs[optWindow]);
                psi.WorkingDirectory = Path.GetDirectoryName(gameExe);
                psi.UseShellExecute = false;
                game = Process.Start(psi);
                status = "PWND is running. Have fun!";
                Invoke((Action)delegate { WindowState = FormWindowState.Minimized; });
            });
        }

        void Work(Action job)
        {
            new Thread(() =>
            {
                try { job(); }
                catch (Exception e) { status = e.Message; }
                busy = false;
            }) { IsBackground = true }.Start();
        }

        void ClickLink(int i)
        {
            if (busy) return;
            if (i == 0)
            {
                busy = true;
                Work(delegate
                {
                    string before = status;
                    string file = Find(RunBackend("report"), "FILE");
                    if (file == null) { status = "Could not make the report."; return; }
                    status = before;
                    Process.Start("explorer.exe", "/select,\"" + file + "\"");
                });
                return;
            }
            if (game != null && !game.HasExited) { status = "Close PWND first."; return; }
            var answer = MessageBox.Show(this, "Remove everything this launcher added to your PWND folder?\n\n" +
                "The game goes back to the way Steam installed it. Your offline progress is kept in\n" + dataDir +
                "\nso it's still there if you come back.", "Uninstall", MessageBoxButtons.OKCancel, MessageBoxIcon.Question);
            if (answer != DialogResult.OK) return;
            busy = true;
            ready = false;
            Work(delegate
            {
                string fail = Find(RunBackend("uninstall"), "FAIL");
                if (fail != null) { status = fail; ready = true; return; }
                failed = true;
                status = "Uninstalled. You can delete this folder now.";
            });
        }

        void OnClosingForm(object sender, FormClosingEventArgs e)
        {
            if (game != null && !game.HasExited && server != null)
            {
                var r = MessageBox.Show(this, "PWND is still running. Closing the launcher stops the server and the game will lose its connection.\n\nClose anyway?",
                                        "PWND Offline", MessageBoxButtons.YesNo, MessageBoxIcon.Warning);
                if (r != DialogResult.Yes) { e.Cancel = true; return; }
            }
            try { if (server != null && !server.HasExited) server.Kill(); } catch { }
        }

        // ------------------------------------------------------------------ animation + input

        void Step()
        {
            phase += 0.016f;
            shownProgress += (targetProgress - shownProgress) * 0.08f;
            if (game != null && game.HasExited && !busy)
            {
                game = null;
                status = "Ready to play!";
                if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
            }
            Invalidate();
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            hoverLaunch = launchRect.Contains(e.Location);
            hoverOpt = -1;
            for (int i = 0; i < optRects.Length; i++) if (optRects[i].Contains(e.Location)) hoverOpt = i;
            hoverLink = -1;
            for (int i = 0; i < linkRects.Length; i++) if (linkRects[i].Contains(e.Location)) hoverLink = i;
            hoverClose = closeRect.Contains(e.Location);
            hoverMin = minRect.Contains(e.Location);
            hoverShop = shopRect.Contains(e.Location);
            hoverTrophies = serverOnline && trophyRect.Contains(e.Location);
            Cursor = (hoverLaunch && ready) || hoverClose || hoverMin || hoverOpt >= 0 || hoverLink >= 0 || hoverShop || hoverTrophies ? Cursors.Hand : Cursors.Default;
            if (dragging)
            {
                Location = new Point(Location.X + e.X - dragStart.X, Location.Y + e.Y - dragStart.Y);
            }
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button != MouseButtons.Left) return;
            if (launchRect.Contains(e.Location)) { pressLaunch = true; return; }
            if (closeRect.Contains(e.Location) || minRect.Contains(e.Location)) return;
            foreach (Rectangle r in optRects) if (r.Contains(e.Location)) return;
            foreach (Rectangle r in linkRects) if (r.Contains(e.Location)) return;
            if (shopRect.Contains(e.Location) || trophyRect.Contains(e.Location)) return;
            dragging = true;
            dragStart = e.Location;
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            dragging = false;
            if (closeRect.Contains(e.Location)) { Close(); return; }
            if (minRect.Contains(e.Location)) { WindowState = FormWindowState.Minimized; return; }
            if (pressLaunch && launchRect.Contains(e.Location)) LaunchGame();
            for (int i = 0; i < optRects.Length; i++) if (!pressLaunch && optRects[i].Contains(e.Location)) ClickOption(i);
            for (int i = 0; i < linkRects.Length; i++) if (!pressLaunch && linkRects[i].Contains(e.Location)) ClickLink(i);
            if (!pressLaunch && shopRect.Contains(e.Location)) BuyCrate();
            if (!pressLaunch && serverOnline && trophyRect.Contains(e.Location)) ShowTrophies();
            pressLaunch = false;
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            base.OnMouseLeave(e);
            hoverLaunch = hoverClose = hoverMin = hoverShop = hoverTrophies = false;
            hoverOpt = hoverLink = -1;
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            base.OnKeyDown(e);
            if (e.KeyCode == Keys.Enter) LaunchGame();
            if (e.KeyCode == Keys.Escape) Close();
        }

        // ------------------------------------------------------------------ drawing

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            int W = ClientSize.Width, H = ClientSize.Height;

            // sky gradient
            using (var bg = new LinearGradientBrush(new Rectangle(0, 0, W, H), Night, Purple, 90f))
                g.FillRectangle(bg, 0, 0, W, H);

            DrawSun(g, W);
            DrawGrid(g, W, H);
            DrawStripes(g, H);

            // horizon glow
            int hy = 300;
            for (int i = 14; i > 0; i--)
                using (var p = new Pen(Color.FromArgb(10, Pink), i * 2))
                    g.DrawLine(p, 0, hy, W, hy);
            using (var p = new Pen(Color.FromArgb(230, Cyan), 2)) g.DrawLine(p, 0, hy, W, hy);

            DrawTitle(g);
            DrawWindowButtons(g);
            DrawProgress(g);
            DrawLaunchButton(g);
            DrawOptions(g);
            DrawShop(g);
            DrawTrophyButton(g);
            DrawFooter(g, W, H);

            // thin frame
            using (var p = new Pen(Color.FromArgb(120, Pink), 1)) g.DrawRectangle(p, 0, 0, W - 1, H - 1);
        }

        void DrawSun(Graphics g, int W)
        {
            var r = new Rectangle(W - 330, 60, 250, 250);
            using (var path = new GraphicsPath())
            {
                path.AddEllipse(r);
                using (var b = new LinearGradientBrush(r, Color.FromArgb(255, 200, 70), Pink, 90f))
                {
                    Region old = g.Clip;
                    g.SetClip(new Rectangle(r.X, r.Y, r.Width, 300 - r.Y));
                    g.FillPath(b, path);
                    // retro slices across the sun
                    for (int i = 0; i < 7; i++)
                    {
                        int y = r.Y + 130 + i * 18;
                        g.FillRectangle(new SolidBrush(Night), r.X - 5, y, r.Width + 10, 3 + i);
                    }
                    g.Clip = old;
                }
            }
        }

        void DrawGrid(Graphics g, int W, int H)
        {
            int hy = 300;
            float scroll = (phase * 0.6f) % 1f;
            using (var pen = new Pen(Color.FromArgb(150, 200, 40, 160), 1.2f))
            {
                // horizontal lines rushing toward the viewer
                for (int i = 0; i < 14; i++)
                {
                    float t = (i + scroll) / 14f;
                    float y = hy + (H - hy) * t * t;
                    pen.Color = Color.FromArgb((int)(40 + 160 * t), 210, 40, 170);
                    g.DrawLine(pen, 0, y, W, y);
                }
                // vanishing lines
                float cx = W / 2f;
                for (int i = -16; i <= 16; i++)
                {
                    pen.Color = Color.FromArgb(110, 210, 40, 170);
                    g.DrawLine(pen, cx + i * 14, hy, cx + i * 160, H);
                }
            }
        }

        void DrawStripes(Graphics g, int H)
        {
            // slanted accent bars like the in-game menu highlights
            using (var b = new SolidBrush(Color.FromArgb(28, Blue)))
            {
                g.FillPolygon(b, new[] { new Point(0, 0), new Point(380, 0), new Point(250, H), new Point(0, H) });
            }
            using (var b = new SolidBrush(Color.FromArgb(22, Pink)))
            {
                g.FillPolygon(b, new[] { new Point(380, 0), new Point(410, 0), new Point(280, H), new Point(250, H) });
            }
        }

        void DrawTitle(Graphics g)
        {
            var state = g.Save();
            // italic shear like the PWND logo
            g.TranslateTransform(54, 40);
            g.MultiplyTransform(new Matrix(1, 0, -0.22f, 1, 0, 0));
            using (var f = new Font("Impact", 120f, FontStyle.Regular, GraphicsUnit.Pixel))
            {
                using (var path = new GraphicsPath())
                {
                    path.AddString("PWND", f.FontFamily, (int)FontStyle.Regular, 150f, new Point(30, 0), StringFormat.GenericTypographic);
                    var m = new Matrix(); m.Translate(7, 7);
                    using (var shadow = (GraphicsPath)path.Clone())
                    {
                        shadow.Transform(m);
                        g.FillPath(new SolidBrush(Color.FromArgb(200, Pink)), shadow);
                    }
                    g.FillPath(Brushes.White, path);
                    using (var pen = new Pen(Color.FromArgb(60, 0, 0, 0), 2)) g.DrawPath(pen, path);
                }
            }
            g.Restore(state);

            using (var f = new Font("Segoe UI", 15f, FontStyle.Bold, GraphicsUnit.Pixel))
            {
                DrawSpaced(g, "OFFLINE  REVIVAL", f, Cyan, 66, 214, 4f);
            }
            using (var f = new Font("Segoe UI", 12f, FontStyle.Regular, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(Color.FromArgb(170, 255, 255, 255)))
            {
                g.DrawString("Real menus  \u2022  bot matches  \u2022  levels, missions & loot", f, b, 68, 242);
            }
        }

        static void DrawSpaced(Graphics g, string s, Font f, Color c, float x, float y, float spacing)
        {
            using (var b = new SolidBrush(c))
                foreach (char ch in s)
                {
                    string t = ch.ToString();
                    g.DrawString(t, f, b, x, y, StringFormat.GenericTypographic);
                    x += g.MeasureString(t, f, 100, StringFormat.GenericTypographic).Width + spacing;
                    if (ch == ' ') x += 4;
                }
        }

        void DrawWindowButtons(Graphics g)
        {
            if (hoverClose) g.FillRectangle(new SolidBrush(Pink), closeRect);
            if (hoverMin) g.FillRectangle(new SolidBrush(Color.FromArgb(60, 255, 255, 255)), minRect);
            using (var p = new Pen(Color.White, 2))
            {
                int cx = closeRect.X + 15, cy = closeRect.Y + 13;
                g.DrawLine(p, cx - 5, cy - 5, cx + 5, cy + 5);
                g.DrawLine(p, cx + 5, cy - 5, cx - 5, cy + 5);
                g.DrawLine(p, minRect.X + 10, minRect.Y + 14, minRect.X + 20, minRect.Y + 14);
            }
        }

        static GraphicsPath Skewed(Rectangle r, int skew)
        {
            var p = new GraphicsPath();
            p.AddPolygon(new[] {
                new Point(r.X + skew, r.Y), new Point(r.Right, r.Y),
                new Point(r.Right - skew, r.Bottom), new Point(r.X, r.Bottom) });
            return p;
        }

        void DrawProgress(Graphics g)
        {
            Color statusColor = failed ? Color.FromArgb(255, 110, 110) : Color.White;
            using (var f = new Font("Segoe UI", 15f, FontStyle.Bold, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(statusColor))
                g.DrawString(status.ToUpperInvariant(), f, b, barRect.X, barRect.Y - 30);

            using (var track = Skewed(barRect, 8))
            {
                g.FillPath(new SolidBrush(Color.FromArgb(170, 8, 4, 24)), track);
                float pct = Math.Max(0f, Math.Min(1f, shownProgress));
                if (pct > 0.005f)
                {
                    var fillRect = new Rectangle(barRect.X, barRect.Y, Math.Max(10, (int)(barRect.Width * pct)), barRect.Height);
                    using (var fill = Skewed(fillRect, 8))
                    using (var lg = new LinearGradientBrush(barRect, failed ? Color.FromArgb(160, 30, 50) : Pink,
                                                            failed ? Color.FromArgb(220, 60, 60) : Cyan, 0f))
                    {
                        g.FillPath(lg, fill);
                        // moving shine
                        if (!ready && !failed)
                        {
                            Region old = g.Clip;
                            g.SetClip(fill);
                            int sx = barRect.X + (int)((phase * 260) % (barRect.Width + 120)) - 60;
                            using (var shine = new LinearGradientBrush(new Rectangle(sx, 0, 60, 10),
                                       Color.FromArgb(0, 255, 255, 255), Color.FromArgb(150, 255, 255, 255), 0f))
                            {
                                shine.SetBlendTriangularShape(0.5f);
                                g.FillRectangle(shine, sx, barRect.Y, 60, barRect.Height);
                            }
                            g.Clip = old;
                        }
                    }
                }
                using (var p = new Pen(Color.FromArgb(150, Cyan), 1)) g.DrawPath(p, track);
            }

            using (var f = new Font("Segoe UI", 13f, FontStyle.Bold, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(Color.FromArgb(200, Cyan)))
            {
                string pct = ((int)Math.Round(Math.Min(1f, shownProgress) * 100)).ToString() + "%";
                SizeF s = g.MeasureString(pct, f);
                g.DrawString(pct, f, b, barRect.Right - s.Width, barRect.Bottom + 6);
            }
        }

        void DrawLaunchButton(Graphics g)
        {
            bool running = game != null && !game.HasExited;
            bool enabled = ready && !running && !busy;
            Rectangle r = launchRect;
            if (enabled && pressLaunch) r.Offset(2, 2);

            using (var path = Skewed(r, 18))
            {
                if (enabled)
                {
                    // pulsing glow
                    float pulse = 0.5f + 0.5f * (float)Math.Sin(phase * 4);
                    for (int i = 6; i > 0; i--)
                        using (var p = new Pen(Color.FromArgb((int)(18 + 20 * pulse), Pink), i * 3))
                            g.DrawPath(p, path);
                    Color top = hoverLaunch ? Color.FromArgb(255, 92, 160) : Pink;
                    using (var lg = new LinearGradientBrush(r, top, Color.FromArgb(170, 25, 95), 90f))
                        g.FillPath(lg, path);
                }
                else
                {
                    g.FillPath(new SolidBrush(Color.FromArgb(150, 60, 55, 90)), path);
                }
                using (var p = new Pen(enabled ? Color.FromArgb(220, 255, 255, 255) : Color.FromArgb(80, 255, 255, 255), 2))
                    g.DrawPath(p, path);
            }

            string text = running ? "RUNNING..." : failed ? "UNAVAILABLE" : ready ? "LAUNCH GAME" : "PLEASE WAIT";
            using (var f = new Font("Impact", 30f, FontStyle.Italic, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(enabled ? Color.White : Color.FromArgb(140, 255, 255, 255)))
            {
                var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center };
                g.DrawString(text, f, b, r, sf);
            }
        }

        void DrawTrophyButton(Graphics g)
        {
            Color gold = Color.FromArgb(255, 200, 60);
            using (var path = Skewed(trophyRect, 8))
            {
                g.FillPath(new SolidBrush(hoverTrophies ? Color.FromArgb(120, gold) : Color.FromArgb(150, 20, 14, 50)), path);
                using (var p = new Pen(Color.FromArgb(serverOnline ? 230 : 80, gold), 1)) g.DrawPath(p, path);
            }
            using (var f = new Font("Segoe UI", 12f, FontStyle.Bold, GraphicsUnit.Pixel))
            using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
            using (var b = new SolidBrush(Color.FromArgb(serverOnline ? 255 : 110, gold)))
                g.DrawString("TROPHIES" + (trophies < 0 ? "" : "   " + trophies + " / " + trophiesTotal), f, b, trophyRect, sf);
        }

        void DrawShop(Graphics g)
        {
            bool can = serverOnline && walletCredits >= walletPrice;
            using (var path = Skewed(shopRect, 8))
            {
                Color fill = !can ? Color.FromArgb(150, 60, 55, 90) : hoverShop ? Color.FromArgb(255, 92, 160) : Pink;
                g.FillPath(new SolidBrush(fill), path);
                using (var p = new Pen(Color.FromArgb(can ? 220 : 90, 255, 255, 255), 1)) g.DrawPath(p, path);
            }
            using (var f = new Font("Segoe UI", 12f, FontStyle.Bold, GraphicsUnit.Pixel))
            using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                g.DrawString("BUY LOOT CRATE  \u2022  " + walletPrice + " CREDITS", f, can ? Brushes.White : new SolidBrush(Color.FromArgb(150, 255, 255, 255)), shopRect, sf);
            using (var f = new Font("Segoe UI", 11f, FontStyle.Regular, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(Color.FromArgb(190, 255, 255, 255)))
            {
                g.DrawString(walletCredits < 0 ? "Credits: --" : "Credits: " + walletCredits + "   Crates: " + walletCrates, f, b,
                             shopRect.X + 4, shopRect.Bottom + 4);
                g.DrawString(shopMsg, f, b, shopRect.X + 4, shopRect.Bottom + 20);
            }
        }

        static readonly string[] Hints = {
            "Click an option to change it.",
            "Bot difficulty in Quick Play. Custom Match has its own setting in the lobby.",
            "FINISHED: the 5 maps with final art. ALL 16: adds the 11 unfinished ones, also in Custom Match and Practice.",
            "CLASSIC: solo and team Deathmatch and Pwn. ALL 11: also Golden Gun, Pwn Zone, Gold Rush and more.",
            "ALL: every cosmetic is yours. EARN: start with the basics and win the rest from loot crates.",
            "How the game window opens. GAME SETTING keeps what you chose in the game's own options.",
            "TEXTURED: materials from the finished maps. ORIGINAL: checkerboard. To make your own, see the textures folder.",
            "Your name in the game. Left empty, it's your Steam name, or \"Player\" when Steam isn't running." };

        void DrawOptions(Graphics g)
        {
            string[] labels = {
                "BOTS  " + DiffNames[optDifficulty],
                "MAPS  " + (optAllMaps ? "ALL 16" : "FINISHED"),
                "MODES  " + (optAllModes ? "ALL 11" : "CLASSIC"),
                "UNLOCKS  " + (optUnlockAll ? "ALL" : "EARN"),
                "SCREEN  " + WindowNames[optWindow],
                "UNFINISHED MAPS  " + (optTextures ? "TEXTURED" : "ORIGINAL"),
                "NAME  " + (optName == "" ? "FROM STEAM" : optName) };
            using (var f = new Font("Segoe UI", 12f, FontStyle.Bold, GraphicsUnit.Pixel))
            using (var sf = new StringFormat(StringFormatFlags.NoWrap) { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center,
                                                                              Trimming = StringTrimming.EllipsisCharacter })
                for (int i = 0; i < optRects.Length; i++)
                    using (var path = Skewed(optRects[i], 8))
                    {
                        g.FillPath(new SolidBrush(hoverOpt == i ? Color.FromArgb(200, Blue) : Color.FromArgb(150, 20, 14, 50)), path);
                        using (var p = new Pen(Color.FromArgb(hoverOpt == i ? 230 : 140, Cyan), 1)) g.DrawPath(p, path);
                        g.DrawString(labels[i], f, Brushes.White, optRects[i], sf);
                    }
            using (var f = new Font("Segoe UI", 11f, FontStyle.Regular, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(Color.FromArgb(150, 255, 255, 255)))
                g.DrawString(Hints[hoverOpt + 1], f, b, 48, 379);
        }

        void DrawFooter(Graphics g, int W, int H)
        {
            Color dot = serverOnline ? Color.FromArgb(70, 230, 120) : failed ? Color.FromArgb(240, 80, 80) : Color.FromArgb(240, 190, 60);
            g.FillEllipse(new SolidBrush(dot), 46, H - 30, 10, 10);
            using (var f = new Font("Segoe UI", 12f, FontStyle.Regular, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(Color.FromArgb(190, 255, 255, 255)))
            {
                string s = "SERVER  " + ServerUrl.Replace("http://", "") + "   " + (serverOnline ? "ONLINE" : failed ? "OFFLINE" : "STARTING");
                g.DrawString(s, f, b, 62, H - 33);
                for (int i = 0; i < linkRects.Length; i++)
                    using (var lb = new SolidBrush(hoverLink == i ? Cyan : Color.FromArgb(150, 255, 255, 255)))
                        g.DrawString(LinkNames[i], f, lb, linkRects[i].X, linkRects[i].Y + 3);
                string hint = ready ? "ENTER  launch      ESC  quit" : "ESC  quit";
                SizeF hs = g.MeasureString(hint, f);
                g.DrawString(hint, f, b, W - hs.Width - 40, H - 33);
            }
        }
    }
}

