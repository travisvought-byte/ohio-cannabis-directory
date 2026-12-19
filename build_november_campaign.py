"""The November 2026 retail fundraiser page, retired.

The campaign ran through November 2026 (Marine Corps birthday, Veterans Day). Owner direction,
December 19, 2026: "take down everything that's passed." The page now forwards to the OhioWeed
business directory, so old links and printed flyers land somewhere useful instead of a dead end.
The authored campaign stays in templates/november-campaign.html for a future run; to bring it
back, restore the earlier version of this script from git history.
"""
from directory_data import ROOT

OUT = ROOT / 'november-campaign.html'
HOME = 'directory.html'
CANONICAL = 'https://ohioweed.org/directory.html'


def page():
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>The November 2026 fundraiser has ended | Ohio Cannabis Directory</title>'
        f'<link rel="canonical" href="{CANONICAL}">'
        f'<meta http-equiv="refresh" content="0; url={HOME}">'
        '<meta name="robots" content="noindex,follow">'
        '<style>body{font:18px/1.5 system-ui,sans-serif;margin:3rem auto;max-width:34rem;padding:0 1rem;color:#16221e;background:#fff}'
        'a{color:#215b76;text-underline-offset:3px}a:focus-visible{outline:3px solid #bb8e36;outline-offset:3px}</style>'
        '<script src="assets/analytics.js"></script></head><body><main>'
        '<h1>The November 2026 fundraiser has ended</h1>'
        f'<p>The campaign ran through Veterans Day. You should be sent to <a href="{HOME}">the Ohio cannabis business directory</a> automatically.</p>'
        '</main></body></html>\n'
    )


def main():
    OUT.write_text(page())


if __name__ == '__main__':
    main()
