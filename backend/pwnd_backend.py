"""PWND Offline Revival backend.

  pwnd_backend serve [--parent PID] [--verbose]   run the local server
  pwnd_backend setup [--game DIR] [--no-steam]    prepare the game (safe to repeat)
  pwnd_backend uninstall                          remove everything setup added to the game
  pwnd_backend report                             make a problem report zip
  pwnd_backend textures                           open a page with the game's textures (docs/RETEXTURING.md)
  pwnd_backend where                              print the game folder

setup/uninstall/report print one line per step: "GAME <dir>", "OK <text>", "FAIL <text>", "NOTFOUND <text>",
"FILE <path>". Exit code 0 = fine.
"""
import argparse
import sys
import traceback


def main(argv=None):
    ap = argparse.ArgumentParser(prog='pwnd_backend')
    sub = ap.add_subparsers(dest='cmd', required=True)
    serve = sub.add_parser('serve')
    serve.add_argument('--parent', type=int)
    serve.add_argument('--verbose', action='store_true')
    for name in ('setup', 'uninstall'):
        p = sub.add_parser(name)
        p.add_argument('--game')
        if name == 'setup':
            p.add_argument('--no-steam', action='store_true', help='Steam is not running')
    sub.add_parser('report')
    sub.add_parser('where')
    sub.add_parser('textures')
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    try:
        if a.cmd == 'serve':
            import server
            return server.run(parent=a.parent, be_verbose=a.verbose)
        if a.cmd == 'report':
            import report
            print('FILE ' + report.make_report())
            return 0
        import setup_game
        try:
            if a.cmd == 'where':
                print('GAME', setup_game.find_game())
                return 0
            if a.cmd == 'textures':
                import os
                from catalogue import make_catalogue
                print('Reading the game textures...', flush=True)
                path, count = make_catalogue()
                print('FILE', path)
                print('OK', count, 'textures')
                os.startfile(path)
                return 0
            steps = setup_game.install(a.game, not a.no_steam) if a.cmd == 'setup' else setup_game.uninstall(a.game)
            for kind, text in steps:
                print(kind, text, flush=True)
            if a.cmd == 'setup':
                setup_game.clean_config()
            return 0
        except setup_game.NotFound as e:
            print('NOTFOUND', e)
            return 2
        except setup_game.SetupError as e:
            print('FAIL', e)
            return 1
    except Exception as e:
        traceback.print_exc()
        print('FAIL', f'{type(e).__name__}: {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
