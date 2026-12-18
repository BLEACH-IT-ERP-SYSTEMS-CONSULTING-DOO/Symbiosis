"""Apply Studio navigation to the authenticated 6.0 pages in memory."""

import re

HEAD = """
<link rel="stylesheet" href="/preferences.css">
<link rel="stylesheet" href="/legacy.css">
<script src="/translations.js"></script>
<script src="/preferences.js"></script>
<script src="/legacy-strings.js"></script>
<script src="/legacy.js" defer></script>
"""
BAR = """<div id="studioBar">
<a href="/"><img src="/mark.svg" width="34" height="34" alt="">Symbiosis
<span>Migration Studio</span></a>
<div id="studioPreferences"></div></div>"""


def page(source):
    # Keep attribution to the project author. Do not change the binary or user documents.
    source = re.sub(
        r"Agentic build[^<]*", '<span data-text="Autor projekta"></span> · Dimitrije Vasov', source
    )
    return source.replace("</head>", HEAD + "</head>", 1).replace("<body>", "<body>" + BAR, 1)
