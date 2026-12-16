// The trophy room: every trophy with its cup and progress. Data comes from the backend (GET /pwnd/trophies).
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

namespace PwndLauncher
{
    class Trophy
    {
        public string Tier, Title, Text, Date;
        public int Have, Goal;
        public bool Won { get { return Date != ""; } }
    }

    class TrophyRoom : Form
    {
        const int CardW = 412, CardH = 74, Gap = 10, Left0 = 26, Top0 = 128, Bottom0 = 18;
        static readonly Color Cyan = Color.FromArgb(43, 217, 197), Night = Color.FromArgb(14, 9, 38);
        static readonly string[] Tiers = { "platinum", "gold", "silver", "bronze" };
        static readonly Color[] Metal = { Color.FromArgb(150, 215, 255), Color.FromArgb(255, 200, 60), Color.FromArgb(205, 212, 224), Color.FromArgb(214, 138, 82) };

        readonly List<Trophy> all;
        List<Trophy> shown;
        int filter = -1;             // index into Tiers, or -1 for all
        int scroll, dragFrom = -1;
        Point moveFrom;
        bool moving;

        public TrophyRoom(List<Trophy> trophies)
        {
            all = trophies;
            Text = "PWND Trophies";
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterParent;
            ClientSize = new Size(900, 620);
            ShowInTaskbar = false;
            DoubleBuffered = true;
            KeyPreview = true;
            BackColor = Night;
            Pick(-1);
        }

        void Pick(int tier)
        {
            filter = tier;
            scroll = 0;
            shown = all.FindAll(t => tier < 0 || t.Tier == Tiers[tier]);
            // what you have first; then what you are closest to
            var order = new Dictionary<Trophy, int>();
            for (int i = 0; i < shown.Count; i++) order[shown[i]] = i;
            shown.Sort((a, b) =>
            {
                int c = b.Won.CompareTo(a.Won);
                if (c == 0 && !a.Won) c = ((double)b.Have / b.Goal).CompareTo((double)a.Have / a.Goal);
                return c != 0 ? c : order[a].CompareTo(order[b]);
            });
            Invalidate();
        }

        int View { get { return ClientSize.Height - Top0 - Bottom0; } }
        int MaxScroll { get { return Math.Max(0, (shown.Count + 1) / 2 * (CardH + Gap) - Gap - View); } }
        Rectangle CloseRect { get { return new Rectangle(ClientSize.Width - 40, 12, 28, 28); } }
        Rectangle Track { get { return new Rectangle(ClientSize.Width - 16, Top0, 6, View); } }
        Rectangle Thumb
        {
            get
            {
                int h = Math.Max(40, View * View / (View + MaxScroll));
                return new Rectangle(Track.X, Track.Y + (MaxScroll == 0 ? 0 : (View - h) * scroll / MaxScroll), Track.Width, h);
            }
        }
        // counter per tier in the header; a click shows only that tier
        Rectangle TierRect(int i) { return new Rectangle(Left0 + i * 128, 78, 120, 34); }

        void ScrollTo(int y) { scroll = Math.Max(0, Math.Min(MaxScroll, y)); Invalidate(); }

        protected override void OnMouseWheel(MouseEventArgs e) { ScrollTo(scroll - e.Delta); }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            if (e.KeyCode == Keys.Escape) Close();
            if (e.KeyCode == Keys.Down) ScrollTo(scroll + CardH + Gap);
            if (e.KeyCode == Keys.Up) ScrollTo(scroll - CardH - Gap);
            if (e.KeyCode == Keys.PageDown) ScrollTo(scroll + View);
            if (e.KeyCode == Keys.PageUp) ScrollTo(scroll - View);
            if (e.KeyCode == Keys.Home) ScrollTo(0);
            if (e.KeyCode == Keys.End) ScrollTo(MaxScroll);
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            if (CloseRect.Contains(e.Location)) { Close(); return; }
            for (int i = 0; i < Tiers.Length; i++)
                if (TierRect(i).Contains(e.Location)) { Pick(filter == i ? -1 : i); return; }
            if (Rectangle.Inflate(Track, 8, 0).Contains(e.Location)) { dragFrom = e.Y - Thumb.Y; return; }
            if (e.Y < Top0) { moving = true; moveFrom = e.Location; }
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            if (moving) { Location = new Point(Left + e.X - moveFrom.X, Top + e.Y - moveFrom.Y); return; }
            if (dragFrom >= 0 && View > Thumb.Height) { ScrollTo((e.Y - dragFrom - Track.Y) * MaxScroll / (View - Thumb.Height)); return; }
            bool hand = CloseRect.Contains(e.Location);
            for (int i = 0; i < Tiers.Length; i++) hand |= TierRect(i).Contains(e.Location);
            Cursor = hand ? Cursors.Hand : Cursors.Default;
        }

        protected override void OnMouseUp(MouseEventArgs e) { moving = false; dragFrom = -1; }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;
            using (var b = new LinearGradientBrush(ClientRectangle, Color.FromArgb(24, 14, 58), Color.FromArgb(52, 14, 78), 60f))
                g.FillRectangle(b, ClientRectangle);

            g.SetClip(new Rectangle(0, Top0, ClientSize.Width, View));
            for (int i = 0; i < shown.Count; i++)
            {
                var r = new Rectangle(Left0 + i % 2 * (CardW + Gap), Top0 + i / 2 * (CardH + Gap) - scroll, CardW, CardH);
                if (r.Bottom > Top0 && r.Top < Top0 + View) DrawCard(g, shown[i], r);
            }
            g.ResetClip();
            if (MaxScroll > 0)
            {
                using (var b = new SolidBrush(Color.FromArgb(40, 255, 255, 255))) g.FillRectangle(b, Track);
                using (var b = new SolidBrush(Color.FromArgb(190, Cyan))) g.FillRectangle(b, Thumb);
            }
            DrawHeader(g);
            using (var p = new Pen(Color.FromArgb(120, Cyan))) g.DrawRectangle(p, 0, 0, ClientSize.Width - 1, ClientSize.Height - 1);
        }

        void DrawHeader(Graphics g)
        {
            int won = all.FindAll(t => t.Won).Count;
            using (var f = new Font("Segoe UI", 28f, FontStyle.Bold | FontStyle.Italic, GraphicsUnit.Pixel))
                g.DrawString("TROPHIES", f, Brushes.White, 20, 18);
            using (var f = new Font("Segoe UI", 15f, FontStyle.Bold, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(Cyan))
                g.DrawString(won + " of " + all.Count + "   (" + (all.Count == 0 ? 0 : won * 100 / all.Count) + "%)", f, b, 182, 30);
            for (int i = 0; i < Tiers.Length; i++)
            {
                List<Trophy> tier = all.FindAll(t => t.Tier == Tiers[i]);
                Rectangle r = TierRect(i);
                using (var b = new SolidBrush(Color.FromArgb(filter == i ? 110 : 50, Metal[i]))) g.FillRectangle(b, r);
                using (var p = new Pen(Color.FromArgb(filter == i ? 255 : 110, Metal[i]))) g.DrawRectangle(p, r);
                DrawCup(g, new RectangleF(r.X + 9, r.Y + 6, 22, 22), Metal[i], true);
                using (var f = new Font("Segoe UI", 13f, FontStyle.Bold, GraphicsUnit.Pixel))
                    g.DrawString(tier.FindAll(t => t.Won).Count + " / " + tier.Count, f, Brushes.White, r.X + 40, r.Y + 8);
            }
            using (var f = new Font("Segoe UI", 11f, FontStyle.Regular, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(Color.FromArgb(150, 255, 255, 255)))
                g.DrawString("Counted when you finish a match against bots.\nClick a cup above to see only that kind.", f, b, 560, 80);
            using (var p = new Pen(Color.White, 2))
            {
                Rectangle c = Rectangle.Inflate(CloseRect, -8, -8);
                g.DrawLine(p, c.Left, c.Top, c.Right, c.Bottom);
                g.DrawLine(p, c.Right, c.Top, c.Left, c.Bottom);
            }
        }

        static void DrawCard(Graphics g, Trophy t, Rectangle r)
        {
            Color metal = Metal[Math.Max(0, Array.IndexOf(Tiers, t.Tier))];
            using (var b = new SolidBrush(t.Won ? Color.FromArgb(60, metal) : Color.FromArgb(120, 12, 8, 34))) g.FillRectangle(b, r);
            using (var p = new Pen(t.Won ? Color.FromArgb(200, metal) : Color.FromArgb(50, 255, 255, 255))) g.DrawRectangle(p, r);
            DrawCup(g, new RectangleF(r.X + 14, r.Y + 14, 46, 46), metal, t.Won);
            int x = r.X + 76;
            using (var f = new Font("Segoe UI", 15f, FontStyle.Bold, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(t.Won ? Color.White : Color.FromArgb(205, 205, 220))) g.DrawString(t.Title, f, b, x, r.Y + 8);
            using (var f = new Font("Segoe UI", 12f, FontStyle.Regular, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(Color.FromArgb(t.Won ? 220 : 165, 255, 255, 255)))
            {
                g.DrawString(t.Text, f, b, x, r.Y + 29);
                string side = t.Won ? t.Date : t.Have + " / " + t.Goal;
                g.DrawString(side, f, b, r.Right - 10 - g.MeasureString(side, f).Width, r.Y + 51);
            }
            if (t.Won) return;
            var bar = new Rectangle(x + 2, r.Y + 57, r.Right - 92 - x, 5);
            using (var b = new SolidBrush(Color.FromArgb(45, 255, 255, 255))) g.FillRectangle(b, bar);
            using (var b = new SolidBrush(metal)) g.FillRectangle(b, bar.X, bar.Y, bar.Width * t.Have / Math.Max(1, t.Goal), bar.Height);
        }

        // A cup on a foot, in a 100 x 100 grid
        static void DrawCup(Graphics g, RectangleF r, Color metal, bool won)
        {
            GraphicsState s = g.Save();
            g.TranslateTransform(r.X, r.Y);
            g.ScaleTransform(r.Width / 100f, r.Height / 100f);
            Color light = won ? metal : Color.FromArgb(70, metal), dark = won ? ControlPaint.Dark(metal, 0.05f) : Color.FromArgb(45, metal);
            using (var p = new Pen(dark, 8)) { g.DrawArc(p, 4, 12, 36, 36, 90, 200); g.DrawArc(p, 60, 12, 36, 36, 250, 200); }
            using (var cup = new GraphicsPath())
            {
                cup.AddLine(20, 4, 80, 4);
                cup.AddBezier(80, 4, 80, 40, 72, 58, 55, 64);
                cup.AddLine(55, 64, 55, 78);
                cup.AddLine(55, 78, 74, 84);
                cup.AddLine(74, 84, 74, 96);
                cup.AddLine(74, 96, 26, 96);
                cup.AddLine(26, 96, 26, 84);
                cup.AddLine(26, 84, 45, 78);
                cup.AddLine(45, 78, 45, 64);
                cup.AddBezier(45, 64, 28, 58, 20, 40, 20, 4);
                cup.CloseFigure();
                using (var b = new LinearGradientBrush(new RectangleF(10, 0, 80, 100), light, dark, 0f)) g.FillPath(b, cup);
            }
            if (won) using (var p = new Pen(Color.FromArgb(150, 255, 255, 255), 6)) g.DrawLine(p, 33, 14, 37, 38);
            g.Restore(s);
        }
    }
}
