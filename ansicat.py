#!/usr/bin/env python3
import argparse
import base64
import fnmatch
import mimetypes
import os
import shutil
import subprocess
import sys
import textwrap
import time
import urllib
import gettext

import netcache
import offthemes
from offutils import is_local, looks_like_base64, looks_like_url, run, term_width, xdg, _LOCALE_DIR, find_root, is_url_blocked, urlify, CMDS, remove_escape_sequences

gettext.bindtextdomain('offpunk', _LOCALE_DIR)
gettext.textdomain('offpunk')
_ = gettext.gettext

def load_READABILITY():
    global Document
    try:
        from readability import Document
        _HAS_READABILITY = True
    except (ModuleNotFoundError, ImportError):
        _HAS_READABILITY = False
    return _HAS_READABILITY

def load_CHARSET():
    global from_path
    try:
        from charset_normalizer import from_path
        _HAS_CHARSET = True
    except ModuleNotFoundError:
        _HAS_CHARSET = False
    return _HAS_CHARSET

def load_HTML():
    try:
        # if bs4 version >= 4.11, we need to silent some xml warnings
        global BeautifulSoup
        global Comment
        global html
        import bs4
        from bs4 import BeautifulSoup, Comment
        import html

        version = bs4.__version__.split(".")
        recent = False
        if int(version[0]) > 4:
            recent = True
        elif int(version[0]) == 4:
            recent = int(version[1]) >= 11
        if recent:
            # As this is only for silencing some warnings, we fail
            # silently. We don’t really care
            try:
                import warnings

                from bs4 import XMLParsedAsHTMLWarning

                warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
            except Exception:
                pass
        _HAS_SOUP = True
    except ModuleNotFoundError:
        _HAS_SOUP = False
    return _HAS_SOUP

def load_UNMERDIFY(options):
    if "ftr_site_config" in options.keys() and options["ftr_site_config"]:
        global unmerdify
        import unmerdify
        return True
    else:
        return False

#if _DO_HTML and not _HAS_READABILITY:
#    print(_("To improve your web experience (less cruft in webpages),"))
#    print(_("please install python3-readability or readability-lxml"))

def load_FEED():
    try:
        global feedparser
        import feedparser
        _DO_FEED = True
    except ModuleNotFoundError:
        _DO_FEED = False
    return _DO_FEED

RENDER_IMAGE_IN_TABLE = False
_RENDER_IMAGE = False

# All this code to know if we render image inline or not
#Do we have chafa >= 1.10 ?
if CMDS["chafa"]:
    # starting with 1.10, chafa can return only one frame
    # we thus requires chafa to be at least 1.10
    # output is "Chafa version M.m.p"
    # check for m < 1.10
    try:
        output = run(CMDS["chafa"] + " --version")
        chafa_major, chafa_minor, rest = output.split("\n")[0].split(" ")[-1].split(".")
        if int(chafa_major) >= 1 and int(chafa_minor) >= 10:
            _RENDER_IMAGE = True
    except Exception:
        pass
#Do we have timg?
if CMDS["timg"]:
    try:
        output = run(CMDS["timg"] + " --version")
    except subprocess.CalledProcessError:
        output = False
    # We don’t deal with timg before 1.3.2 (looping options)
    if output and output[5:10] > "1.3.2":
        _RENDER_IMAGE = True
if not _RENDER_IMAGE:
    print(_("To render images inline, you need either chafa >= 1.10 or timg > 1.3.2"))

# return ANSI text that can be show by less
def inline_image(img_file, width):
    # We don’t even try displaying pictures that are not there
    if not os.path.exists(img_file):
        return ""
    # Chafa is faster than timg inline. Let use that one by default
    # But we keep a list of "inlines" (possible commands to use)
    # just in case chafa fails
    inlines = []
    ansi_img = ""
    # We avoid errors by not trying to render non-image files
    if CMDS["file"]:
        mime = run(CMDS["file"] + " -b --mime-type %s", parameter=img_file).strip()
        if "image" not in mime:
            return ansi_img
    if CMDS["chafa"]:
        # -O 0 remove optimisation and allows every line to be the same length
        inlines.append(CMDS["chafa"] + " -O 0 --bg white -t 1 -s %s -f symbols --animate=off")
    if CMDS["timg"]:
        inlines.append(CMDS["timg"] + " --frames=1 -p q -g %sx1000")
    image_success = False
    while not image_success and len(inlines) > 0:
        cmd = inlines.pop(0) % width + " %s"
        try:
            ansi_img = run(cmd, parameter=img_file)
            image_success = True
        except Exception as err:
            ansi_img = "***IMAGE ERROR***\n%s…\n…%s" % (str(err)[:50], str(err)[-50:])
    return ansi_img


def terminal_image(img_file):
    # This code will try chafa first and, if it fails, try timg
    cmds = []
    if CMDS["chafa"]:
        cmds.append(CMDS["chafa"] + " -C on -d 0 --bg white")
    if CMDS["timg"]:
        cmds.append(CMDS["timg"] + " --loops=1 -C")
    image_success = False
    while not image_success and len(cmds) > 0:
        cmd = cmds.pop(0) + " %s"
        try:
            run(cmd, parameter=img_file, direct_output=True)
            image_success = True
        except Exception as err:
            print(err)

# This function returns a MIME based on the gopher selector
# List available here:
# gopher://spike.nagatha.fr/0/phlog/2025/2025-11-11-07-07-ChatGPT-tells-me-about-Gopher-selectors.txt 
def get_gopher_mime(url):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "gopher":
        mime = mimetypes.guess_type(path)[0]
    elif len(parsed.path) >= 2:
        itemtype = parsed.path[1]
        path = parsed.path[2:]
    else:
        itemtype = "1"
        path = ""
    if itemtype == "0":
        if path.endswith(".xml"):
            mime = "application/xml"
        else:
            mime = "text/gemini"
    elif itemtype == "1":
        mime = "text/gopher"
    elif itemtype == "h":
        mime = "text/html"
    elif itemtype in ("g", "I", "d","p"):
        mime = mimetypes.guess_type(path)[0]
    elif itemtype in ("9", "s", ";"):
        mime = "binary"
    elif itemtype in ("r","X"):
        mime = "application/rss+xml"
    else:
        mime = "text/gopher"
    return mime

# First, we define the different content->text renderers, outside of the rest
# (They could later be factorized in other files or replaced)
class AbstractRenderer:
    def __init__(self, content, url, center=True,redirects={},**kwargs):
        self.url = url
        #base url is used to construct relative urls (see <base> in html)
        self.base = None
        self.body = str(content)
        # there’s one rendered text and one links table per mode
        self.rendered_text = {}
        self.links = {}
        self.images = {}
        self.title = None
        self.validity = True
        self.temp_files = {}
        self.center = center
        self.last_mode = "readable"
        self.theme = offthemes.default
        self.options = kwargs
        # self.mime should be used only in renderer with multiple mime
        self.mime = None
        # The library used to clean the HTML
        self.cleanlib = {} 
        #url redirections
        self.redirects = redirects

    def display(self, mode=None, directdisplay=False):
        wtitle = self.get_formatted_title()
        if mode == "source":
            body = self.body
        else:
            body = wtitle + "\n" + self.get_body(mode=mode)
            if "linkmode" in self.options:
                # Available linkmode are "none" and "end".
                if self.options["linkmode"] == "end":
                    links = self.get_links(mode=mode)
                    for i in range(len(links)):
                        body += "[%s] %s\n" % (i + 1, links[i])
        if directdisplay:
            print(body)
            return True
        else:
            return body

    #Return True if it should bypass less and access directly the terminal
    def has_direct_display(self):
        return False

    #Return True if it is able to render the content.
    #Return False if the content is of a format not supported by ansicat
    def is_format_supported(self):
        return True

    def set_theme(self, theme):
        if theme:
            self.theme.update(theme)

    def get_theme(self):
        return {k:v for k,v in self.theme.items() if not k.startswith("_")}

    def set_redirects(self, redirects):
        self.redirects = redirects

    # This class hold an internal representation of the HTML text
    class representation:
        def __init__(self, width, title=None, center=True, theme={},options={}):
            self.title = title
            self.center = center
            self.final_text = ""
            self.opened = []
            self.width = width
            self.last_line = ""
            self.last_line_colors = {}
            self.last_line_center = False
            self.new_paragraph = True
            self.i_indent = ""
            self.s_indent = ""
            self.r_indent = ""
            self.current_indent = ""
            self.disabled_indents = None
            # each color is an [open,close] pair code
            self.theme = theme
            self.options = options
            self.colors = offthemes.colors

        def _insert(self, color, open=True):
            if open:
                o = 0
            else:
                o = 1
            pos = len(self.last_line)
            # we remember the position where to insert color codes
            if pos not in self.last_line_colors:
                self.last_line_colors[pos] = []
            # Two inverse code cancel each other
            if [color, int(not o)] in self.last_line_colors[pos]:
                self.last_line_colors[pos].remove([color, int(not o)])
            else:
                self.last_line_colors[pos].append([color, o])  # +color+str(o))

        # Take self.last line and add ANSI codes to it before adding it to
        # self.final_text.
        def _endline(self):
            if len(self.last_line.strip()) > 0:
                for c in self.opened:
                    self._insert(c, open=False)
                nextline = ""
                added_char = 0
                # we insert the color code at the saved positions
                while len(self.last_line_colors) > 0:
                    pos, colors = self.last_line_colors.popitem()
                    # popitem iterates LIFO.
                    # So we go, backward, to the pos (starting at the end of last_line)
                    # but we only act if there are true colors at the position
                    if len(colors) > 0:
                        nextline = self.last_line[pos:] + nextline
                        ansicol = "\x1b["
                        for c, o in colors:
                            ansicol += self.colors[c][o] + ";"
                        ansicol = ansicol[:-1] + "m"
                        nextline = ansicol + nextline
                        added_char += len(ansicol)
                        self.last_line = self.last_line[:pos]
                nextline = self.last_line + nextline
                if self.last_line_center:
                    # we have to care about the ansi char while centering
                    width = term_width() + added_char
                    nextline = nextline.strip().center(width)
                    self.last_line_center = False
                else:
                    # should we lstrip the nextline in the addition ?
                    # nextline.lstrip() is breaking AsciiArt and I don’t remember
                    # why it is there. Trying to replace it with a "rstrip"
                    nextline = self.current_indent + nextline.rstrip() + self.r_indent
                    self.current_indent = self.s_indent
                self.final_text += nextline
                self.last_line = ""
                self.final_text += "\n"
                for c in self.opened:
                    self._insert(c, open=True)
            else:
                self.last_line = ""

        def center_line(self):
            if "disabled_center_line" not in self.options:
                self.last_line_center = True

        def open_theme(self, element):
            if element in self.theme:
                colors = self.theme[element]
                for c in colors:
                    self.open_color(c)
                return True
            else:
                return False

        def close_theme(self, element):
            if element in self.theme:
                colors = self.theme[element]
                for c in colors:
                    self.close_color(c)

        def open_color(self, color):
            if color in self.colors and color not in self.opened:
                self._insert(color, open=True)
                self.opened.append(color)

        def close_color(self, color):
            if color in self.colors and color in self.opened:
                self._insert(color, open=False)
                self.opened.remove(color)

        def close_all(self):
            if len(self.opened) > 0:
                self.last_line += "\x1b[0m"
                self.opened.clear()

        def startindent(self, indent, sub=None, reverse=None):
            self._endline()
            self.i_indent = indent
            self.current_indent = indent
            if sub:
                self.s_indent = sub
            else:
                self.s_indent = indent
            if reverse:
                self.r_indent = reverse
            else:
                self.r_indent = ""

        def endindent(self):
            self._endline()
            self.i_indent = ""
            self.s_indent = ""
            self.r_indent = ""
            self.current_indent = ""

        def _disable_indents(self):
            self.disabled_indents = []
            self.disabled_indents.append(self.current_indent)
            self.disabled_indents.append(self.i_indent)
            self.disabled_indents.append(self.s_indent)
            self.disabled_indents.append(self.r_indent)
            self.endindent()

        def _enable_indents(self):
            if self.disabled_indents:
                self.current_indent = self.disabled_indents[0]
                self.i_indent = self.disabled_indents[1]
                self.s_indent = self.disabled_indents[2]
                self.r_indent = self.disabled_indents[3]
            self.disabled_indents = None

        def newline(self):
            self._endline()

        # A new paragraph implies 2 newlines (1 blank line between paragraphs)
        # But it is only used if didn’t already started one to avoid plenty
        # of blank lines. force=True allows to bypass that limit.
        # new_paragraph becomes false as soon as text is entered into it
        def newparagraph(self, force=False):
            if force or not self.new_paragraph:
                self._endline()
                self.final_text += "\n"
                self.new_paragraph = True

        def add_space(self):
            if len(self.last_line) > 0 and self.last_line[-1] != " ":
                self.last_line += " "

        def _title_first(self, intext=None):
            if self.title:
                if not self.title == intext:
                    self._disable_indents()
                    self.open_theme("title")
                    self.add_text(self.title)
                    self.close_all()
                    self.newparagraph()
                    self._enable_indents()
                self.title = None

        # Beware, blocks are not wrapped nor indented and left untouched!
        # They are mostly useful for pictures and preformatted text.
        def add_block(self, intext, theme=None, preformat_wrap=False):
            # If necessary, we add the title before a block
            self._title_first()
            # we don’t want to indent blocks
            self._endline()
            self._disable_indents()
            # we have to apply the theme for every line in the intext
            # applying theme to preformatted is controversial as it could change it
            # We wrap preformatted text if requested or if it is set in the option
            if "preformat_wrap" in self.options:
                preformwrap = preformat_wrap or self.options["preformat_wrap"]
            else:
                preformwrap = preformat_wrap
            if theme:
                block = ""
                lines = intext.split("\n")
                for l in lines:
                    self.open_theme(theme)
                    if preformwrap:
                        self.add_text(l)
                    else:
                        self.last_line += self.current_indent + l
                    self.close_theme(theme)
                    self._endline()
                self.last_line += "\n"
            # one thing is sure : we need to keep unthemed blocks for images!
            else:
                self.final_text += self.current_indent + intext
                self.new_paragraph = False
                self._endline()
            self._enable_indents()

        def add_text(self, intext):
            self._title_first(intext=intext)
            lines = []
            last = self.last_line + intext
            self.last_line = ""
            # With the following, we basically cancel adding only spaces
            # on an empty line
            if len(last.strip()) > 0:
                self.new_paragraph = False
            else:
                last = last.strip()
            if len(last) > self.width:
                width = self.width - len(self.current_indent) - len(self.r_indent)
                spaces_left = len(last) - len(last.lstrip())
                spaces_right = len(last) - len(last.rstrip())
                # Despite the name, the `drop_whitespace` option (enabled by
                # default) explicitly preserves whitespace at the start of the
                # text, unless the word is too long with the leading whitespace
                # but fits without it. `initial_indent` is always preserved.
                lines = textwrap.wrap(last.lstrip(), width,
                                      initial_indent=last[:spaces_left])
                while len(lines) > 1:
                    l = lines.pop(0)
                    self.last_line += l
                    self._endline()
                if len(lines) == 1:
                    li = lines[0]
                    self.last_line += li + spaces_right * " "
            else:
                self.last_line = last

        def get_final(self):
            self.close_all()
            self._endline()
            # if no content, we still add the title
            self._title_first()
            lines = self.final_text.splitlines()
            lines2 = []
            termspace = shutil.get_terminal_size()[0]
            # Following code insert blank spaces to center the content
            if self.center and termspace > term_width():
                margin = int((termspace - term_width()) // 2)
            else:
                margin = 0
            for l in lines:
                lines2.append(margin * " " + l)
            return "\n".join(lines2)

    def get_subscribe_links(self):
        return [[self.url, self.get_mime(), self.get_title()]]

    def is_valid(self):
        return self.validity

    def set_mode(self, mode):
        self.last_mode = mode

    def get_mode(self):
        return self.last_mode

    def get_cleanlib(self):
        if self.last_mode in self.cleanlib.keys():
            return self.cleanlib[self.last_mode]
        else:
            return _("No cleaning found for mode") + " %s"%self.last_mode

    def get_link(self, nb):
        links = self.get_links()
        if nb not in range(1, len(links)+1):
            print(_("%s is not a valid link for %s") % (nb, self.url))
            return 0
        else:
            return links[nb - 1]

    # get_title is about the "content title", so the title in the page itself
    def get_title(self):
        return "Abstract title"

    def get_page_title(self):
        title = self.get_title()
        if not title or len(title) == 0:
            title = self.get_url_title()
        else:
            title += " (%s)" % self.get_url_title()
        return title

    def get_formatted_title(self,linksnbr=True):
        title = self.get_url_title()
        nbr = len(self.get_links())
        if is_local(self.url):
            title += " (%s items)" % nbr
            str_last = "local file"
        else:
            str_last = "last accessed on %s" % time.ctime(
                netcache.cache_last_modified(self.url)
            )
            if linksnbr:
                title += " (%s links)" % nbr
        return self._window_title(title, info=str_last)

    # this function is about creating a title derived from the URL
    def get_url_title(self):
        # small intelligence to try to find a good name for a capsule
        # we try to find either ~username or /users/username
        # else we fallback to hostname
        if not self.url:
            return ""
        if is_local(self.url):
            splitpath = self.url.split("/")
            filename = splitpath[-1]
            return filename
        return find_root(self.url,return_value="name")

    # This function return a list of URL which should be downloaded
    # before displaying the page (images in HTML pages, typically)
    def get_images(self, mode=None):
        if not mode:
            mode = self.last_mode
        if mode not in self.images:
            self.get_body(mode=mode)
            # we also invalidate the body that was done without images
            self.rendered_text.pop(mode)
        if mode in self.images:
            return self.images[mode]
        else:
            return []

    # This function will give gemtext to the gemtext renderer
    def prepare(self, body, mode=None):
        return [[body, None]]

    def _build_body_and_links(self, mode, width=None):
        if not width:
            width = term_width()
        prepared_bodies = self.prepare(self.body, mode=mode)
        self.rendered_text[mode] = ""
        self.links[mode] = []
        for b in prepared_bodies:
            results = None
            size = len(self.links[mode])
            if b[1] in _FORMAT_RENDERERS:
                r = _FORMAT_RENDERERS[b[1]](b[0], self.url, center=self.center)
                results = r.render(b[0], width=width, mode=mode, startlinks=size)
            else:
                results = self.render(b[0], width=width, mode=mode, startlinks=size)
            if results:
                self.rendered_text[mode] += results[0] + "\n"
                # we should absolutize all URLs here
                for l in results[1]:
                    ll = l.split()
                    if len(ll) > 0:
                        try:
                            abs_l = urllib.parse.urljoin(self.url, ll[0])
                        except Exception:
                            print(_(
                                "Urljoin Error: Could not make an URL out of %s and %s"
                                % (self.url, ll)
                                ))
                    else:
                        abs_l = self.url
                    self.links[mode].append(abs_l)
                #for l in self.get_subscribe_links()[1:]:
                #    self.links[mode].append(l[0])

    def get_body(self, width=None, mode=None):
        if not mode:
            mode = self.last_mode
        if mode not in self.rendered_text:
            self._build_body_and_links(mode, width)
        return self.rendered_text[mode]

    def get_links(self, mode=None):
        if not mode:
            mode = self.last_mode
        if mode not in self.links:
            self._build_body_and_links(mode)
        return self.links[mode]

    def _window_title(self, title, info=None):
        title_r = self.representation(term_width(), theme=self.theme,options=self.options)

        protocol = "unknown"
        if is_local(self.url):
            protocol = "local"
        else:
            protocol = self.url.split("://")[0]

        title_r.open_theme("window_title_protocol_" + protocol)
        title_r.add_text(protocol + " > " )
        title_r.close_theme("window_title_protocol_" + protocol)

        title_r.open_theme("window_title")
        title_r.add_text(title)
        title_r.close_theme("window_title")
        if info:
            title_r.open_theme("window_subtitle")
            title_r.add_text("   (%s)" % info)
            title_r.close_theme("window_subtitle")
        return title_r.get_final()

    # An instance of AbstractRenderer should have a 
    # self.render(body,width=,mode=,startlinks=0) method.
    # It returns a tuple (rendered_body,[list of links])
    # 3 modes are used : readable (by default), full and links_only (the fastest, when
    # rendered content is not used, only the links are needed)
    # The prepare() function is called before the rendering. It is useful if
    # your renderer output in a format suitable for another existing renderer (such as gemtext)
    # The prepare() function output a list of tuple. Each tuple is [output text, format] where
    # format should be in _FORMAT_RENDERERS. If None, current renderer is used


# A renderer for format that are not supported
class FakeRenderer(AbstractRenderer):
    def set_mime(self,mime):
        self.mime = mime
    def get_mime(self):
        return self.mime
    def get_title(self):
        filename = self.url.split("/")[-1]
        if not filename:
            filename = self.url
        return filename

    def is_format_supported(self):
        return False

    def render(self,body,width=None,**kwargs):
        gemtext = "\n"
        gemtext += "File %s is of format %s.\n"%(self.get_title(),self.mime)
        gemtext += "It cannot be rendered in your terminal.\n"
        gemtext += "Use \"open\" to open the file using an external handler"
        r = self.representation(width, theme=self.theme,options=self.options)
        for line in gemtext.splitlines():
            r.newline()
            if len(line.strip()) == 0:
                r.newparagraph(force=True)
            else:
                r.add_text(line.rstrip())
        return r.get_final(), []

class PlaintextRenderer(AbstractRenderer):
    def get_mime(self):
        return "text/plain"

    def get_title(self):
        if self.title:
            return self.title
        elif self.body:
            lines = self.body.splitlines()
            if len(lines) > 0:
                # If not title found, we take the first 50 char
                # of the first line
                title_line = lines[0].strip()
                if len(title_line) > 50:
                    title_line = title_line[:49] + "…"
                self.title = title_line
                return self.title
            else:
                self.title = "Empty Page"
                return self.title
        else:
            return "(unknown)"

    def render(self, gemtext, width=None, mode=None, startlinks=0):
        r = self.representation(width, theme=self.theme,options=self.options)
        links = []
        for line in gemtext.splitlines():
            r.newline()
            if len(line.strip()) == 0:
                r.newparagraph(force=True)
            else:
                if "://" in line:
                    words = line.split()
                    for w in words:
                        if "://" in w and looks_like_url(w):
                            links.append(w)
                r.add_text(line)
        return r.get_final(), links

class FtpRenderer(AbstractRenderer):
    def get_mime(self):
        return "text/netcache_ftp_index"

    def get_title(self):
        return "Ftp listing"

    def render(self, gemtext, width=None, mode=None, startlinks=0):
        r = self.representation(width, theme=self.theme,options=self.options)
        links = []
        r.open_theme("title")
        r.add_text(self.get_title())
        r.close_theme("title")
        for line in gemtext.splitlines():
            r.newline()
            if len(line.strip()) == 0:
                r.newparagraph(force=True)
            else:
                #create a link for every line
                words = line.split()
                url = self.url + words[-1]

                # hack for links to directories
                # so far, lines starting with, e.g., 'drwxr-sr-x' and not '-rw-r--r--'
                if line.startswith('d') and not url.endswith('/'):
                    url = url + "/"

                linkline = url + " " + words[-1]
                links.append(linkline)
                number = len(links) + startlinks
                towrap = "[%s] " % str(number) + line
                # If the link point to a page that has been cached less than
                # 600 seconds after this page, we consider it as a new_link
                current_modif = netcache.cache_last_modified(self.url)
                link_modif = netcache.cache_last_modified(url)
                if (
                    current_modif
                    and link_modif
                    and current_modif - link_modif < 600
                    and r.open_theme("new_link")
                ):
                    theme = "new_link"
                elif r.open_theme("oneline_link"):
                    theme = "oneline_link"
                else:
                    theme = "link"
                    r.open_theme("link")

                r.add_text(towrap)
                r.close_theme(theme)
        return r.get_final(), links

# Gemtext Rendering Engine
class GemtextRenderer(AbstractRenderer):
    def get_mime(self):
        return "text/gemini"

    def get_title(self):
        if self.title:
            return self.title
        elif self.body:
            lines = self.body.splitlines()
            for line in lines:
                if line.startswith("#"):
                    self.title = line.strip("#").strip()
                    return self.title
            if len(lines) > 0:
                # If not title found, we take the first 50 char
                # of the first line
                title_line = lines[0].strip()
                if len(title_line) > 50:
                    title_line = title_line[:49] + "…"
                self.title = title_line
                return self.title
            else:
                self.title = "Empty Page"
                return self.title
        else:
            return "(unknown)"

    # render_gemtext
    def render(self, gemtext, width=None, mode=None, startlinks=0):
        if not width:
            width = term_width()
        r = self.representation(width, theme=self.theme,options=self.options)
        links = []
        hidden_links = []
        preformatted = False

        def format_link(url, index, name=None):
            if "://" in url:
                protocol, address = url.split("://", maxsplit=1)
                protocol = " %s" % protocol
            else:
                address = url
                protocol = ""
            if "gemini" in protocol or "list" in protocol:
                protocol = ""
            if not name:
                name = address
            line = "[%d%s] %s" % (index, protocol, name)
            return line

        for line in gemtext.splitlines():
            r.newline()
            if line.startswith("```"):
                preformatted = not preformatted
                if preformatted:
                    r.open_theme("preformatted")
                else:
                    r.close_theme("preformatted")
            elif preformatted:
                # infinite line to not wrap preformatted
                r.add_block(line + "\n", theme="preformatted")
            elif len(line.strip()) == 0:
                r.newparagraph(force=True)
            elif line.startswith("=>"):
                strippedline = line[2:].strip()
                if strippedline:
                    links.append(strippedline)
                    splitted = strippedline.split(maxsplit=1)
                    url = splitted[0]
                    # We join with current root in case it is relative
                    abs_url = urllib.parse.urljoin(self.url, url )
                    name = None
                    if len(splitted) > 1:
                        name = splitted[1]
                    link = format_link(url, len(links) + startlinks, name=name)
                    # If the link point to a page that has been cached less than
                    # 600 seconds after this page, we consider it as a new_link
                    current_modif = netcache.cache_last_modified(self.url)
                    link_modif = netcache.cache_last_modified(url)
                    # Let’s see first if this is a picture
                    image_displayed = False
                    if (
                        _RENDER_IMAGE
                        and not self.url.startswith("list://")
                        # check if images are enabled in Gemini!
                        and "gemini_images" in self.options.keys()
                        and self.options["gemini_images"]
                        # Check that it looks like an image
                       # and link_modif  # There’s a valid cache for link target 
                        and url[-4:].lower() in [".jpg",".png",".gif","jpeg"] 
                        and netcache.is_cache_valid(abs_url)
                    ):
                        ansi_img = ""
                        try:
                            # 4 followings line are there to translate the URL into cache path
                            img = netcache.get_cache_path(abs_url)
                            renderer = ImageRenderer(img, abs_url)
                            # Image width is set in the option to 40 by default
                            # it cannot be bigger than the width of the text
                            if "images_size" in self.options.keys() and width and \
                                                width > self.options["images_size"] :
                                size = self.options["images_size"]
                            else:
                                size = width
                            ansi_img += renderer.get_body(width=size, mode="inline")
                            image_displayed = True
                        except Exception as err:
                            # we sometimes encounter really bad formatted files or URL
                            # we fall back to normal links in that case
                            image_displayed = False
                        r.add_block(ansi_img)
                        r.open_theme("image_link")
                        r.center_line()
                        theme = "image_link"
                    #theme for blocked URL
                    elif is_url_blocked(url,self.redirects) \
                         and r.open_theme("blocked_link"):
                        theme = "blocked_link"
                    #theme for recently updated URL
                    elif (
                        current_modif
                        and link_modif
                        and current_modif - link_modif < 600
                        and r.open_theme("new_link")
                    ):
                        theme = "new_link"
                    elif r.open_theme("oneline_link"):
                        theme = "oneline_link"
                    else:
                        theme = "link"
                        r.open_theme("link")
                    startpos = link.find("] ") + 2
                    r.startindent("", sub=startpos * " ")
                    r.add_text(link)
                    r.close_theme(theme)
                    r.endindent()
            elif line.startswith("* "):
                line = line[1:].lstrip("\t ")
                r.startindent("• ", sub="  ")
                r.add_text(line)
                r.endindent()
            elif line.startswith(">"):
                line = line[1:].lstrip("\t ")
                r.startindent("> ")
                r.open_theme("blockquote")
                r.add_text(line)
                r.close_theme("blockquote")
                r.endindent()
            elif line.startswith("###"):
                line = line[3:].lstrip("\t ")
                if r.open_theme("subsubtitle"):
                    theme = "subsubtitle"
                else:
                    r.open_theme("subtitle")
                    theme = "subtitle"
                r.add_text(line)
                r.close_theme(theme)
            elif line.startswith("##"):
                line = line[2:].lstrip("\t ")
                r.open_theme("subtitle")
                r.add_text(line)
                r.close_theme("subtitle")
            elif line.startswith("#"):
                line = line[1:].lstrip("\t ")
                if not self.title:
                    self.title = line
                r.open_theme("title")
                r.add_text(line)
                r.close_theme("title")
            else:
                if "://" in line:
                    words = line.split()
                    for w in words:
                        if "://" in w and looks_like_url(w):
                            hidden_links.append(w)
                r.add_text(line.rstrip())
        links += hidden_links
        return r.get_final(), links


class EmptyRenderer(GemtextRenderer):
    def get_mime(self):
        return "text/empty"

    def prepare(self, body, mode=None):
        text = "(empty file)"
        return [[text, "GemtextRenderer"]]


class GopherRenderer(AbstractRenderer):
    def get_mime(self):
        return "text/gopher"

    def get_title(self):
        if not self.title:
            self.title = ""
            if self.body:
                firstline = self.body.splitlines()[0]
                firstline = firstline.split("\t")[0]
                if firstline.startswith("i"):
                    firstline = firstline[1:]
                self.title = firstline
        return self.title

    # menu_or_text
    def render(self, body, width=None, mode=None, startlinks=0):
        if not width:
            width = term_width()
        try:
            render, links = self._render_goph(
                body, width=width, mode=mode, startlinks=startlinks
            )
        except Exception as err:
            print(_("Error rendering Gopher "), err)
            r = self.representation(width, theme=self.theme,options=self.options)
            r.add_block(body)
            render = r.get_final()
            links = []
        return render, links

    def _render_goph(self, body, width=None, mode=None, startlinks=0):
        if not width:
            width = term_width()
        # This was copied straight from Agena (then later adapted)
        links = []
        r = self.representation(width, theme=self.theme,options=self.options)
        for line in self.body.split("\n"):
            r.newline()
            if line.startswith("i"):
                towrap = line[1:].split("\t")[0]
                if len(towrap.strip()) > 0:
                    r.add_block(towrap+"\n")
                else:
                    r.newparagraph()
            elif line.strip() not in [".", ""]:
                parts = line.split("\t")
                parts[-1] = parts[-1].strip()
                if parts[-1] == "+":
                    parts = parts[:-1]
                if len(parts) == 4:
                    name, path, host, port = parts
                    # If line starts with TAB, there’s no name.
                    # We thus hide this line
                    if name:
                        itemtype = name[0].strip("/")
                        name = name[1:]
                        if port == "70":
                            port = ""
                        else:
                            port = ":%s" % port
                        if itemtype == "h" and path.startswith("URL:"):
                            url = path[4:]
                        else:
                            # some gophermap lines include a selector without a leading "/"
                            # gopher://some.domain/1phlog/ is valid
                            # this is perfectly valid, and offpunk shouldn't modify the selectors
                            # if not path.startswith("/") and itemtype:
                            #     path = "/" + path
                            url = "gopher://%s%s/%s%s" % (host, port, itemtype, path)
                        linkline = url + " " + name
                        links.append(linkline)
                        number = len(links) + startlinks
                        protocol = ""
                        if not url.startswith("gopher"):
                            protocol = " " + url.split("://")[0]
                        towrap = "[%s%s] " % (str(number), protocol) + name
                        # If the link point to a page that has been cached less than
                        # 600 seconds after this page, we consider it as a new_link
                        current_modif = netcache.cache_last_modified(self.url)
                        link_modif = netcache.cache_last_modified(url)
                        if (
                            current_modif
                            and link_modif
                            and current_modif - link_modif < 600
                            and r.open_theme("new_link")
                        ):
                            theme = "new_link"
                        elif r.open_theme("oneline_link"):
                            theme = "oneline_link"
                        else:
                            theme = "link"
                            r.open_theme("link")
                        r.add_text(towrap)
                        r.close_theme(theme)
                else:
                    r.add_text(line)
        return r.get_final(), links


class FolderRenderer(GemtextRenderer):
    # it was initialized with:
    # self.renderer = FolderRenderer("",self.get_cache_path(),datadir=xdg("data"))
    def __init__(self, content, url, center=True, datadir=None):
        super().__init__(content, url, center=center)
        self.datadir = datadir

    def get_mime(self):
        return "Directory"

    def prepare(self, body, mode=None):
        def get_first_line(l):
            path = os.path.join(listdir, l + ".gmi")
            with open(path) as f:
                first_line = f.readline().strip()
                f.close()
            if first_line.startswith("#"):
                return first_line
            else:
                return None

        def write_list(l):
            body = ""
            for li in l:
                #making sure we don’t write ".gmi"
                if l != "":
                    path = "list:///%s" % li
                    r = renderer_from_file(netcache.get_cache_path(path))
                    size = len(r.get_links())
                    body += "=> %s %s (%s items)\n" % (str(path), li, size)
            return body

        listdir = os.path.join(self.datadir, "lists")
        self.title = "My lists"
        lists = []
        if os.path.exists(listdir):
            listfiles = os.listdir(listdir)
            if len(listfiles) > 0:
                for l in listfiles:
                    #We only take gmi files
                    if l.endswith(".gmi"):
                        # removing the .gmi at the end of the name
                        lists.append(l[:-4])
        if len(lists) > 0:
            body = ""
            my_lists = []
            system_lists = []
            subscriptions = []
            frozen = []
            lists.sort()
            for l in lists:
                # we don’t do anything with home which is ".gmi" thus ""
                if l in ["history", "to_fetch", "archives", "tour"]:
                    system_lists.append(l)
                elif l != "":
                    first_line = get_first_line(l)
                    if first_line and "#subscribed" in first_line:
                        subscriptions.append(l)
                    elif first_line and "#frozen" in first_line:
                        frozen.append(l)
                    else:
                        my_lists.append(l)
            if len(my_lists) > 0:
                body += _("\n## Bookmarks Lists (updated during sync)\n")
                body += write_list(my_lists)
            if len(subscriptions) > 0:
                body += _("\n## Subscriptions (new links in those are added to tour)\n")
                body += write_list(subscriptions)
            if len(frozen) > 0:
                body += _("\n## Frozen (fetched but never updated)\n")
                body += write_list(frozen)
            if len(system_lists) > 0:
                body += _("\n## System Lists\n")
                body += write_list(system_lists)
            return [[body, None]]


class FeedRenderer(GemtextRenderer):
    def get_mime(self):
        return "application/rss+xml"

    def is_valid(self):
        if load_FEED():
            try:
                parsed = feedparser.parse(self.body)
            except Exception:
                parsed = False
        else:
            return False
        if not parsed:
            return False
        elif parsed.bozo:
            #print("bozo "+str(parsed.bozo_exception))
            return False
        else:
            # If the second element is <rss, no doubt
            if self.body.split(">")[1].startswith("<rss"):
                return True
            # If not, we may suspect a HTML file if there
            # is no entry in the ffed
            else:
                return len(parsed.entries) > 0

    def get_title(self):
        if not self.title:
            self.get_body()
        return self.title

    def prepare(self, content, mode=None, width=None):
        if not mode:
            mode = self.last_mode
        if not width:
            width = term_width()
        self.title = "RSS/Atom feed"
        toreturn = []
        page = ""
        if load_FEED():
            parsed = feedparser.parse(content)
        else:
            page += "Please install python-feedparser to handle RSS/Atom feeds\n"
            self.validity = False
            return page
        if parsed.bozo:
            page += "Invalid RSS feed\n\n"
            page += str(parsed.bozo_exception)
            self.validity = False
        else:
            if "title" in parsed.feed:
                t = parsed.feed.title
            else:
                t = "Unknown"
            self.title = "%s (XML feed)" % t
            title = "# %s" % self.title
            page += title + "\n"
            if "updated" in parsed.feed:
                page += "Last updated on %s\n\n" % parsed.feed.updated
            if "subtitle" in parsed.feed:
                page += parsed.feed.subtitle + "\n"
            if "link" in parsed.feed:
                page += "=> %s\n" % parsed.feed.link
            page += "\n## Entries\n"
            toreturn.append([page, None])
            if len(parsed.entries) < 1:
                self.validity = False
            postslist = ""
            for i in parsed.entries:
                if "link" in i:
                    line = "=> %s " % i.link
                elif "links" in i and len(i.links) > 0:
                    link = None
                    j = 0
                    while not link and j < len(i.links):
                        link = i.links[j].href
                    if link:
                        line = "=> %s " % link
                    else:
                        line = "* "
                else:
                    line = "* "
                if "published" in i:
                    # sometimes fails so protect it
                    try:
                        pub_date = time.strftime("%Y-%m-%d", i.published_parsed)
                        line += pub_date + " : "
                    except Exception:
                        pass
                if "title" in i:
                    line += "%s" % (i.title)
                if "author" in i:
                    line += " (by %s)" % i.author
                if mode == "full":
                    toreturn.append([line, None])
                    if "summary" in i:
                        toreturn.append([i.summary, "text/html"])
                        toreturn.append(["------------", None])
                else:
                    postslist += line + "\n"
            # If each posts is append to toreturn, a \n is inserted
            # between each item of the list. I don’t like it. Hence this hack
            if mode != "full":
                toreturn.append([postslist, None])
        return toreturn


class ImageRenderer(AbstractRenderer):
    def get_mime(self):
        return "image/*"

    def is_valid(self):
        if _RENDER_IMAGE:
            return True
        else:
            return False

    def get_links(self, mode=None):
        return []

    def get_title(self):
        return "Picture file"

    def render(self, img, width=None, mode=None, startlinks=0):
        # with inline, we use symbols to be rendered with less.
        # else we use the best possible renderer.
        if mode in ["full_links_only", "links_only"]:
            return "", []
        if not width:
            width = term_width()
            spaces = 0
        else:
            spaces = int((term_width() - width) // 2)
        ansi_img = inline_image(img, width)
        # Now centering the image
        lines = ansi_img.splitlines()
        new_img = ""
        # What if the picture is smaller than requested width?
        # We try to measure it with the number of "m" or " " in the longest line.
        # when not optimized, there are always 2 m per symbols
        # Yes, this is a naughty ANSI hack
        longestline = 0
        for l in lines:
            linelength = l.count("[0m")
            #print("DEBUG: linelength "+str(linelength))
            if linelength > longestline: longestline = linelength
        #print("DEBUG: longestline: "+str(longestline))
        newspaces = (width - longestline) //2 + 1
        #print("DEBUG: newspaces: "+str(newspaces))
        if newspaces > spaces and longestline < width:
            spaces = newspaces
        #print("DEBUG: spaces: "+str(spaces))
        for l in lines:
            new_img += spaces * " " + l + "\n"
        return new_img, []

    def has_direct_display(self):
        return _RENDER_IMAGE

    def display(self, mode=None, directdisplay=False):
        wtitle = self.get_formatted_title()
        if not directdisplay:
            body = wtitle + "\n" + self.get_body(mode=mode)
            return body
        else:
            print(wtitle) #_window_title() called already from get_formatted_title()
            terminal_image(self.body)
            return True


# Converts an HTML table to an ansi table
# based on https://html.spec.whatwg.org/multipage/tables.html#table-processing-model (numeric comments refer to algorithm steps)
class HtmlTable(object):
    def __init__(self, url, **kwargs):
        self.url = url  # note: needed for any cache referencing (e.g. img)
        self.row_groups = []
        self.x_width = 0         # 1.
        self.y_height = 0        # 2.
        self.pending_tfoot = []  # 3.
        self.slots = {}          # 4. (y,x) (note: y,x reversed from algorithm)
        self.y_current = 0       # 10.
        self.dg_cells = []       # 11.
        self.theme = offthemes.default
        self.table_style = offthemes.table_styles.get(self.theme.get("_table_style", "ascii"))
        self.options = kwargs

    def _build_rows(self, tr):
        if self.y_height == self.y_current:   # 1.
            self.y_height += 1
            # TODO? assert self.y_current <= self.y_height
        x_current = 0         # 2.
        self._do_dg_cells()   # 3.
        cells = tr.find_all(['th', 'td'], recursive=False)
        if len(cells) == 0:   # 4.
            self.y_current += 1
            return
        c_celli = 0            # 5.
        while c_celli < len(cells):     # 19.
            c_cell = cells[c_celli]     # 5. 18.
            # 6. Cells
            while x_current < self.x_width and self.slots.get((self.y_current, x_current)) is not None:
                x_current += 1
            if x_current == self.x_width:
                self.x_width += 1   # 7.
                # TODO? assert x_current <= self.x_width
            colspan = 1
            if c_cell.get("colspan"):   # 8.
                colspan = c_cell.get("colspan")
                try:
                    colspan = int(colspan)
                    if colspan > 0:
                        colspan = min(colspan, 1000)
                    else:
                        colspan = 1
                except:
                    colspan = 1
            rowspan = 1
            if c_cell.get("rowspan"):   # 9.
                rowspan = c_cell.get("rowspan")
                try:
                    rowspan = int(rowspan)
                    if rowspan < 0:
                        rowspan = 1     # error
                    elif rowspan > 0:
                        rowspan = min(rowspan, 65534)
                    else:
                        rowspan = 0
                except:
                    rowspan = 1
            cgd = False      # 10.
            if rowspan == 0:
                cgd = True
                rowspan = 1  # 11.
            if self.x_width < x_current + colspan:
                self.x_width = x_current + colspan    # 12.
            if self.y_height < self.y_current + rowspan:
                self.y_height = self.y_current + rowspan    # 13.
            # 14.
            c = {"x": x_current, "y": self.y_current, "w": colspan, "h": rowspan, "name":c_cell.name}

            contents=str(c_cell)  # we want html still
            contents = contents+"<span></span>"  # add span to force render inside, i.e. avoid bs4 treating as flat, simple string
            subr = set_renderer(contents, self.url, "text/html")
            subr.center = False
            subr.options["disabled_center_line"] = True  # prevent img/link centering
            # we now set_mode to avoid "readable" (default) otherwise readability would often truncate the cell contents
            if RENDER_IMAGE_IN_TABLE:   # TODO perhaps expose this option to front-end?
                subr.set_mode("full")
            else:
                subr.set_mode("full_links_only")
            sb, subr_links = subr.render(contents, add_title=False, startlinks=self.startlinks+len(self.links))
            self.links.extend(subr_links)   # note: extends caller's links directly
            if RENDER_IMAGE_IN_TABLE:
                # extends caller's images directly: but we add the new ones as self.mode to match the caller's mode (so get_images (filtered by mode) will find them)
                if self.mode not in self.images:
                    self.images[self.mode] = []
                for sub_mode in subr.images:    # TODO: review - combining these modes seems wrong... but if caller is using "readable" and we're avoiding "readable" it seems the only way
                    self.images[self.mode].extend(subr.images[sub_mode])
            # else avoid caching images in the table if we're not going to use them

            v = sb.split("\n")  # expand into lines once here
            c["data"] = v
            for x in range(colspan):
                for y in range(rowspan):
                    if self.slots.get((self.y_current + y, x_current + x)) is not None:
                        # TODO? perhaps continue instead of raising, and log the details
                        raise Exception(_("Invalid table: overlapping cells"))
                    self.slots[(self.y_current + y, x_current + x)] = c     # note: y,x
            # TODO? assign_header_cells()
            if cgd:
                self.dg_cells.append({"cell":c, "cell_x":x_current, "width":colspan})   # 15.
            x_current += colspan    # 16.
            c_celli += 1    # 18.

        self.y_current += 1 # 17.
        return

    def _do_dg_cells(self):
        for i, dg_cell in enumerate(self.dg_cells):
            for x in range(dg_cell["width"]):
                if self.slots.get((self.y_current, dg_cell["cell_x"] + x)) is not None:
                    # TODO? perhaps continue instead of raising, and log the details
                    raise Exception(_("Invalid table: overlapping cells"))
                self.slots[(self.y_current, dg_cell["cell_x"] + x)] = dg_cell["cell"]     # note: y,x

    def _end_row_group(self):
        while self.y_current < self.y_height:
            self._do_dg_cells()
            self.y_current += 1
        self.dg_cells = []

    def _build_row_groups(self, element):
        y_start = self.y_height  # 1.
        all_trs = element.find_all('tr', recursive=False)  # i.e. directly below
        for ri, tr in enumerate(all_trs):   # 2.
            self._build_rows(tr)
        if self.y_height > y_start:  # 3.
            self.row_groups.append((y_start, self.y_height - 1, element.name))
        self._end_row_group() # 4.

    def _build_from_html_spec(self, element):
        # ignore captions for now    # 6.
        all_elements = element.find_all(['colgroup', 'thead', 'tbody', 'tfoot', 'tr'], recursive=False)  # 8. + 12. i.e. directly below table
        for c_ei, c_e in enumerate(all_elements):   # 7. 12. Rows 17. 18.
            if c_e.name == "colgroup":  # 9.
                # ignore
                continue            # 12.
            if c_e.name == "tr":    # 13.
                self._build_rows(c_e)
                continue
            self._end_row_group()       # 14.
            if c_e.name == "tfoot":     # 15.
                self.pending_tfoot.append(c_e)
                continue
            if c_e.name == "thead" or c_e.name == "tbody":  # 16.
                self._build_row_groups(c_e)
            # else assert?
        for c_ei, c_e in enumerate(self.pending_tfoot):     # 19. End
            self._build_row_groups(c_e)
        # 20.
        if False:  # ignore such errors     # TODO perhaps instead, detect and remove the empty row/col slot
            for y in range(self.y_height):
                if all(self.slots.get((y, x)) is None for x in range(self.x_width)):
                    raise Exception(_("Invalid table: empty slot row"))
            for x in range(self.x_width):
                if all(self.slots.get((y, x)) is None for y in range(self.y_height)):
                    raise Exception(_("Invalid table: empty slot column"))
        return

    # Build a table border line to suit the nearby cells: line_typ must map into a table_style entry
    # if separator == True (experimental) then it will be a line between cell rows (different from an outer border or title line etc.)
    # note: currently heuristic-based but could be improved, perhaps using some kind of "9-slice welding-matrix"
    def _build_table_border_line(self, line_typ, ri, separator=False):
        if self.table_style[line_typ] == "":
            return ""   # skip sep entirely, e.g. compact
        row_parts = []
        actual_ci = 0
        left_side = self.table_style[line_typ][0]
        right_side = self.table_style[line_typ][3]
        default = {"w":0, "h":0}
        for ci in range(self.x_width):
            if self.slots.get((ri, actual_ci)) is None:
                continue

            colspan = self.slots[(ri, actual_ci)]["w"]

            for sci in range(colspan):
                if self.slots.get((ri, actual_ci + sci)) is None:
                    continue

                sh = self.slots.get((ri, actual_ci + sci), default)      # slot here
                sr = self.slots.get((ri, actual_ci + sci + 1), default)    # slot right
                sb = self.slots.get((ri + 1, actual_ci + sci), default)    # slot below
                sd = self.slots.get((ri + 1, actual_ci + sci + 1), default)  # slot diagonal
                sh_span = sh["h"] > 1 or sh["w"] > 1
                sr_span = sr["h"] > 1 or sr["w"] > 1
                sb_span = sb["h"] > 1 or sb["w"] > 1
                sd_span = sd["h"] > 1 or sd["w"] > 1

                cell_width = self.cell_widths[actual_ci + sci]

                cell_pad = self.table_style[line_typ][1]
                cell_sep = self.table_style[line_typ][1]
                cell_char = self.table_style[line_typ][1]

                if separator:
                    if sh_span:   #case 0
                        cell_sep = " "
                        cell_pad = " "
                        if sb_span:  # TODO refine
                            cell_char = " "     #TODO? m[1]

                row_parts.append("{cell_pad}{:{align}{size}}{cell_pad}".format(cell_char * cell_width, align="^", size=cell_width, cell_pad=cell_pad * self.table_style["padsize"]))

                if sci < colspan - 1:  # note: -1: we're just inter-span borders here
                    if line_typ == "t" or line_typ == "b":
                        pass  # no messing
                    else:
                        if sb_span:
                            if not sd_span:
                                cell_sep = self.table_style["t"][0]  #case 6b ┌
                            else:
                                if not(separator and sh_span) and not sd["w"] > 1 and not sb["w"] > 1:
                                    if sh_span:
                                        cell_sep = self.table_style["t"][2]  #case 4c ┬
                        else:   # not sb_span
                            if sd_span:
                                cell_sep = self.table_style["t"][3]  #case 4b ┐
                            else:
                                cell_sep = self.table_style["t"][2]  #case 4 ┬
                    row_parts.append(cell_sep)

            cell_sep = self.table_style[line_typ][2]      #case 1

            if line_typ == "t":
                pass  # no messing
            else:
                if actual_ci == 0:  # only left mods
                    if separator:
                        if sh_span:
                            if sb_span:
                                left_side = self.table_style["m"][0]      #left side |
                if actual_ci >= self.x_width - colspan:  # only right mods
                    if separator:
                        if sh_span:
                            if sb_span:
                                right_side = self.table_style["m"][3]      #right side |
                else:
                    # calc right hand border of cell (assuming one follows, else right side added below)
                    # TODO more refinement needed? especially for combined/connected col and row spans
                    if sb_span and sd_span:
                        if ri != 0:
                            if sr_span:
                                if not sh_span and sd["w"] > 1:
                                    cell_sep = self.table_style["b"][3]  #case 5b ┘
                                else:
                                    cell_sep = self.table_style["m"][2]  #case 2c |
                            elif sh_span and sb["w"] > 1:   #sb
                                cell_sep = self.table_style["b"][0]  #case 2b └
                            elif sh["h"] > 1 and sb["h"] > 1:
                                cell_sep = self.table_style["s"][0]  #case 6 left ├
                            else:
                                cell_sep = self.table_style["b"][2]  #case 2 ┴
                        else:
                            cell_sep = self.table_style["b"][2]  #case 2 ┴
                    if sb_span and not sd_span and not sr_span:
                        if separator:
                            if sh_span:
                                cell_sep = self.table_style["s"][0]  #case 6 left ├
                    if not sb_span and sd_span and sr_span:
                        cell_sep = self.table_style["s"][3]      #case 7 right ┤

            actual_ci += colspan
            if actual_ci >= self.x_width:
                break

            row_parts.append(cell_sep)

        row_parts.append(right_side)
        toreturn = "".join(row_parts)
        return left_side + toreturn

    # Build an ansi table from an HTML table
    # note: extends links, extends images
    def render(self, element, mode, links, images, startlinks=0):
        if links is None:
            links = []
        if images is None:
            images = {}
        try:
            self.mode = mode
            self.links = links  # i.e. directly extend as we go
            self.startlinks = startlinks
            self.images = images  # i.e. directly merge/extend as we go

            self.table_style = offthemes.table_styles.get(self.theme.get("_table_style", "ascii"))

            # build the model from the html
            self._build_from_html_spec(element)

            # map each ri to an rgi (or None)
            rgs = [None for ri in range(self.y_height)]
            for rgi, rg in enumerate(self.row_groups):
                for i in range(rg[1] + 1 - rg[0]):
                    rgs[rg[0] + i] = rgi

            # now calculate the maximums and any alignments (done post-build to include any nested content at the correct width)
            # TODO: iterate over this and word-wrap any long, shallow cells in narrow unspanned columns (this could get complicated/iterative)
            cell_aligns = {}    # initially store True if all numeric, then set to alignment symbol once we've seen all rows
            self.cell_widths = {}
            self.cell_heights = {}
            for ri in range(self.y_height):
                rgi =rgs[ri]
                for ci in range(self.x_width):
                    # note: for spans we process twice: TODO perhaps ignore some (skip spread)

                    sh = self.slots.get((ri, ci))
                    if sh is None:
                        continue

                    colspan = sh["w"]

                    cell_lines = sh["data"]

                    mx = 0
                    all_numeric = cell_aligns.get((rgi, ci), True)     # default True if empty
                    if cell_lines:
                        if len(cell_lines) > self.cell_heights.get(ri, 0):
                            self.cell_heights[ri] = len(cell_lines)
                        mx = max([len(remove_escape_sequences(l)) for l in cell_lines])

                        # TODO if some have ., maybe align on floating points (would need to cast as float and add .precf to formatter)
                        # - maybe better to leave potential floats left-aligned or try to append 0s to even out fractional parts?
                        all_numeric = all([c.strip().translate({ord(ch): '' for ch in ['.',',','-','+',',','%','$','€','￥','£','₽','฿']}).isnumeric() for c in cell_lines])
                    # else empty cell

                    # if we span multiple columns, spread content (evenly)
                    spread = max(1, colspan)
                    mx, rm = divmod(mx,  spread)
                    cmx = mx + rm if (sh["x"], sh["y"]) == (ci, ri) else mx
                    # # note: weak version (forward share only): should really do same for preceding colspans
                    if cmx >= self.cell_widths.get(ci, 0):  # >= so we always set 1st one
                        self.cell_widths[ci] = cmx

                    if sh["name"] == "th":
                        all_numeric = False
                    cell_aligns[(rgi, ci)] = cell_aligns.get((rgi, ci), True) and all_numeric

            # TODO perhaps set any thead alignments to follow corresponding tbody alignment
            for ci in cell_aligns:
                align = self.options.get("table_align", "auto")  # can be: auto < ^ >
                if align == "auto":
                    if cell_aligns[ci]:
                        align = ">"
                    else:
                        align = "<"
                cell_aligns[ci] = align

            # build the table output
            cell_pad = self.table_style["padsize"]  # this many pad chars on either side of cell contents
            parts = []  # lines
            tsep = self._build_table_border_line("t", 0)
            if tsep:
                parts.append(tsep)
            row_group = None
            for ri in range(self.y_height):
                tsep = None

                last_row_group = row_group
                row_group = rgs[ri]
                if ri != 0 and row_group != last_row_group:  # add section separator
                    # TODO we can add different separator based on rg[2] (i.e. group name)
                    tsep = self._build_table_border_line("s", ri-1)   # pass ri-1 to ensure correct bordering
                    if tsep:
                        parts.append(tsep)

                row_height = self.cell_heights.get(ri, 0)
                for li in range(row_height):    # typically 1
                    row_parts = []
                    actual_ci = 0

                    for ci in range(self.x_width):
                        sh = self.slots.get((ri, actual_ci))
                        if sh is None:
                            continue

                        # note: rendering line li of each cell in this row, from left-to-right
                        # note: for spans we process twice: TODO perhaps ignore some
                        colspan = sh["w"]

                        v = ""  # skipped one way or another
                        if (sh["x"], sh["y"]) == (actual_ci, ri):
                            cell_lines = sh["data"]
                            if cell_lines is not None:
                                cell_height = len(cell_lines)
                                vpad = int((row_height - cell_height) * 0.5)
                                if vpad <= li < cell_height+vpad:
                                    v = cell_lines[li - vpad]
                                else:
                                    v = ""  # missing = vertical padding
                        # else skipped

                        extra = len(v) - len(remove_escape_sequences(v))    # remove any hidden escaping
                        cell_width = extra - (2*cell_pad + 1*len("|"))   # remove pads and separator for 1 cell: they will be added on in .format below
                        for sci in range(colspan):
                            cell_width += self.cell_widths[actual_ci + sci] + (2*cell_pad + 1*len("|"))    # include cell pads and separator per newly spanned cell
                        row_parts.append("{cell_pad}{:{align}{size}}{cell_pad}".format(v, align=cell_aligns[(row_group, actual_ci)], size=cell_width, cell_pad=self.table_style["m"][1] * cell_pad))
                        actual_ci += colspan
                        if actual_ci >= self.x_width:
                            break

                    parts.append("{}{}{}".format(self.table_style["m"][0], self.table_style["m"][2].join(row_parts), self.table_style["m"][3]))

                if self.options.get("table_separators", "false").lower() != "false":  # experimental - TODO get working with all styles and add more span tests (perhaps move into table_styles)
                    if not (ri == self.y_height-1 or rgs[ri+1] != row_group):  # not bottom nor upcoming separator
                        tsep = self._build_table_border_line("s", ri, separator=True)
                        if tsep:
                            parts.append(tsep)

            tsep = self._build_table_border_line("b", self.y_height-1)
            if tsep:
                parts.append(tsep)

            render_all = "\n".join(parts)
        except Exception as err:
            print(_("Error rendering table"), err)
            render_all = _("Error rendering table") + "{}".format(err)
        return render_all


class HtmlRenderer(AbstractRenderer):
    def __init__(self, content, url, center=True,redirects={},**kwargs):
        super().__init__(content, url, center=True,redirects={},**kwargs)
        self.DO_HTML = load_HTML()
        self.HAS_READABILITY = load_READABILITY()
        self.soup = None

    #This method build the "soup" document only once to be reused later
    #This is the full HTML
    def has_soup(self):
        if not self.soup and self.DO_HTML and self.body:
            self.soup = BeautifulSoup(self.body, "html.parser")
        if self.soup:
            return True
        else: 
            return False

    def get_mime(self):
        return "text/html"

    def is_valid(self):
        if not self.DO_HTML:
            print(
                _("HTML document detected. Please install python-bs4 and python-readability.")
            )
        return self.DO_HTML and self.validity

    def get_subscribe_links(self):
        subs = []
        if self.has_soup() :
            subs = [[self.url, self.get_mime(), self.get_title()]]
            links = self.soup.find_all("link", rel="alternate", recursive=True)
            for l in links:
                ty = l.get("type")
                if ty:
                    if "rss" in ty or "atom" in ty or "feed" in ty:
                        # some rss links are relatives: we absolutise_url
                        sublink = urllib.parse.urljoin(self.url, l.get("href"))
                        subs.append([sublink, ty, l.get("title")])
        return subs

    def get_title(self):
        if self.title:
            return self.title
        elif self.DO_HTML and self.body:
            if self.HAS_READABILITY:
                try:
                    readable = Document(self.body)
                    self.title = readable.short_title()
                    return self.title
                except Exception:
                    pass
            if self.has_soup() and self.soup.title:
                self.title = str(self.soup.title.string)
            else:
                self.title = ""
            return self.title
        else:
            return ""

    def get_base_url(self):
        if not self.base :
            if self.has_soup():
                if self.soup.base :
                    base = self.soup.base.get("href")
                    self.base = urllib.parse.urljoin(self.url,base)
                else:
                    self.base = self.url
            else:
                self.base = self.url
        return self.base
    # Our own HTML engine (crazy, isn’t it?)
    # Return [rendered_body, list_of_links]
    # mode is either links_only, readable or full
    def render(self, body, mode=None, width=None, add_title=True, startlinks=0):
        if not mode:
            mode = self.last_mode
        if not width:
            width = term_width()
        if not self.DO_HTML:
            print(
                _("HTML document detected. Please install python-bs4 and python-readability.")
            )
            return
        # This method recursively parse the HTML
        r = self.representation(
            width, title=self.get_title(), center=self.center, theme=self.theme
            ,options=self.options)
        links = []
        # You know how bad html is when you realize that space sometimes meaningful, sometimes not.
        # CR are not meaningful. Except that, sometimes, they should be interpreted as spaces.
        # HTML is real crap. At least the one people are generating.

        def render_image(src, width=None, mode=None):
            ansi_img = ""
            imgurl, imgdata = looks_like_base64(src, self.get_base_url())
            if (
                _RENDER_IMAGE
                and mode not in ["full_links_only", "links_only"]
                and imgurl
            ):
                try:
                    # 4 followings line are there to translate the URL into cache path
                    img = netcache.get_cache_path(imgurl)
                    if imgdata:
                        os.makedirs(os.path.dirname(img), exist_ok=True)
                        with open(img, "wb") as cached:
                            cached.write(base64.b64decode(imgdata))
                            cached.close()
                    if netcache.is_cache_valid(img):
                        renderer = ImageRenderer(img, imgurl)
                        # Image width is set in the option to 40 by default
                        # it cannot be bigger than the width of the text
                        if "images_size" in self.options.keys() and width and \
                                            width > self.options["images_size"] :
                            size = self.options["images_size"]
                        else:
                            size = width
                        ansi_img = "\n" + renderer.get_body(width=size, mode="inline")
                except Exception as err:
                    # we sometimes encounter really bad formatted files or URL
                    ansi_img = (
                        textwrap.fill("[BAD IMG] %s - %s" % (err, src), width) + "\n"
                    )
            return ansi_img

        def sanitize_string(string):
            # never start with a "\n"
            # string = string.lstrip("\n")
            string = string.replace("\r", "").replace("\n", " ").replace("\t", " ")
            #now we replace the rarely found Start of guarded area
            string = string.replace("\x96","–").replace("\x91","'").replace("\x92","’")
            # remove soft hyphens
            string = string.replace("\u00ad","")
            endspace = string.endswith(" ") or string.endswith("\xa0")
            startspace = string.startswith(" ") or string.startswith("\xa0")
            toreturn = string.replace("\n", " ").replace("\t", " ").strip()
            while "  " in toreturn:
                toreturn = toreturn.replace("  ", " ")
            toreturn = html.unescape(toreturn)
            if (
                endspace
                and not toreturn.endswith(" ")
                and not toreturn.endswith("\xa0")
            ):
                toreturn += " "
            if (
                startspace
                and not toreturn.startswith(" ")
                and not toreturn.startswith("\xa0")
            ):
                toreturn = " " + toreturn
            return toreturn

        def recursive_render(element, indent="", preformatted=False):
            if element.name in ["blockquote", "dd"]:
                r.newparagraph()
                r.startindent("   ", reverse="     ")
                for child in element.children:
                    r.open_theme("blockquote")
                    recursive_render(child, indent="\t")
                    r.close_theme("blockquote")
                r.endindent()
            elif element.name in ["div", "p", "dt"]:
                r.newparagraph()
                for child in element.children:
                    recursive_render(child, indent=indent)
                r.newparagraph()
            elif element.name in ["span"]:
                r.add_space()
                for child in element.children:
                    recursive_render(child, indent=indent)
                r.add_space()
            elif element.name in ["h1", "h2", "h3", "h4", "h5", "h6"]:
                if element.name in ["h1"]:
                    r.open_theme("title")
                elif element.name in ["h2", "h3"]:
                    r.open_theme("subtitle")
                elif element.name in ["h4", "h5", "h6"]:
                    if not r.open_theme("subsubtitle"):
                        r.open_theme("subtitle")
                r.newparagraph()
                for child in element.children:
                    recursive_render(child)
                    # r.close_all()
                r.close_all()
                r.newparagraph()
            elif element.name in ["code", "tt","abbr"]:
                for child in element.children:
                    recursive_render(child, indent=indent, preformatted=True)
            elif element.name in ["pre"]:
                r.newparagraph()
                r.add_block(element.text,theme="preformatted",preformat_wrap=True)
                r.newparagraph(force=True)
            elif element.name in ["li"]:
                r.startindent(" • ", sub="   ")
                for child in element.children:
                    recursive_render(child, indent=indent)
                r.endindent()
            elif element.name in ["table"]:
                # stop recursing here via this recursive_render
                htable = HtmlTable(self.url, **self.options)  # this now handles the recursion
                render_all = htable.render(element, mode, links, self.images, startlinks=startlinks)   # note: modifies links/self.images
                #print("DEBUG: table\n" + render_all)
                r.add_block(render_all)
                # no more recursing here: dead-end
            # note: "tr" is now handled within HtmlTable.render (or would drop through below as a default element)
            elif element.name in ["td", "th"]:
                # note: these are now hit directly from within HtmlTable.render
                # TODO style th differently from td e.g. bold and centred
                for child in element.children:
                    recursive_render(child)
            # italics
            elif element.name in ["em", "i"]:
                r.open_color("italic")
                for child in element.children:
                    recursive_render(child, indent=indent, preformatted=preformatted)
                r.close_color("italic")
            # bold
            elif element.name in ["b", "strong"]:
                r.open_color("bold")
                for child in element.children:
                    recursive_render(child, indent=indent, preformatted=preformatted)
                r.close_color("bold")
            elif element.name == "a":
                link = element.get("href")
                # support for images nested in links
                if link:
                    # First, we transform any space that can be found in that link
                    link = urlify(link)
                    text = ""
                    imgtext = ""
                    #normal link, not image
                    normal_link = True
                    #display link to the picture?
                    display_this_picture = False
                    # we display images first in a link
                    for child in element.children:
                        if child.name == "img":
                            recursive_render(child)
                            display_this_picture = True
                            normal_link = False
                            #print( "%s same as previous link %s ?"%(link,str(links[-1])))
                    # we check if the link is the same as the image itself
                    # if so, it is the last link in the links list
                    # We will not display the link if it is the same or if
                    # pointing to a blocked URL
                    abs_url = urllib.parse.urljoin(self.get_base_url(),link)
                    if not normal_link and len(links) > 0:
                        last_link = links[-1].split()
                        if len(last_link) > 0:
                            different_urls = abs_url != last_link[0]
                            blocked = is_url_blocked(abs_url,self.redirects)
                            display_this_picture = different_urls and not blocked
                    if display_this_picture:
                        imgtext = "[IMG LINK %s]"
                    if display_this_picture or normal_link:
                        links.append(link + " " + text)
                        link_id = str(len(links) + startlinks)
                    if is_url_blocked(link,self.redirects) \
                        and r.open_theme("blocked_link"):
                        linktheme = "blocked_link"
                    else:
                        linktheme = "link"
                        r.open_theme(linktheme)
                    for child in element.children:
                        if child.name != "img":
                            recursive_render(child, preformatted=preformatted)
                    if display_this_picture:
                        r.center_line()
                        r.add_text(imgtext % link_id)
                    elif normal_link:
                        r.add_text(" [%s]" % link_id)
                    r.close_theme(linktheme)
                else:
                    # No real link found
                    for child in element.children:
                        recursive_render(child, preformatted=preformatted)
            elif element.name == "img":
                src = element.get("src")
                text = ""
                alt = element.get("alt")
                if alt:
                    alt = sanitize_string(alt)
                    text += "[IMG] %s" % alt
                else:
                    text += "[IMG]"
                if src:
                    if mode not in self.images:
                        self.images[mode] = []
                    abs_url, data = looks_like_base64(src, self.get_base_url())
                    # if abs_url is None, it means we don’t support
                    # the image (such as svg+xml). So we hide it.
                    # But we first check if there’s a data-src
                    if not abs_url:
                        src = element.get("data-src")
                        abs_url, data = looks_like_base64(src,self.get_base_url())
                    # Do not even try to show IMG from blocked URL
                    if abs_url and not is_url_blocked(abs_url,self.redirects):
                        ansi_img = render_image(src, width=width, mode=mode)
                        abs_url = urlify(abs_url)
                        links.append(abs_url + " " + text)
                        self.images[mode].append(abs_url)
                        link_id = " [%s]" % (len(links) + startlinks)
                        r.add_block(ansi_img)
                        r.open_theme("image_link")
                        r.center_line()
                        r.add_text(text + link_id)
                        r.close_theme("image_link")
                        r.newline()

            elif element.name == "video":
                poster = element.get("poster")
                src = element.get("src")
                for child in element.children:
                    if not src:
                        if child.name == "source":
                            src = child.get("src")
                text = ""
                if poster:
                    ansi_img = render_image(poster, width=width, mode=mode)
                alt = element.get("alt")
                if alt:
                    alt = sanitize_string(alt)
                    text += "[VIDEO] %s" % alt
                else:
                    text += "[VIDEO]"

                if poster:
                    if mode not in self.images:
                        self.images[mode] = []
                    poster_url, d = looks_like_base64(poster, self.get_base_url())
                    if poster_url:
                        vid_url, d2 = looks_like_base64(src, self.get_base_url())
                        self.images[mode].append(poster_url)
                        r.add_block(ansi_img)
                        r.open_theme("image_link")
                        r.center_line()
                        if vid_url and src:
                            links.append(vid_url + " " + text)
                            link_id = " [%s]" % (len(links) + startlinks)
                            r.add_text(text + link_id)
                        else:
                            r.add_text(text)
                        r.close_theme("image_link")
                        r.newline()
                elif src:
                    vid_url, d = looks_like_base64(src, self.get_base_url())
                    links.append(vid_url + " " + text)
                    link_id = " [%s]" % (len(links) + startlinks)
                    r.open_theme("image_link")
                    r.center_line()
                    r.add_text(text + link_id)
                    r.close_theme("image_link")
                    r.newline()

            elif element.name == "br":
                r.newline()
                #weirdly, it seems that BS4 sometimes parse elements after <br>
                #as children of <br>
                for child in element.children:
                    recursive_render(child, indent=indent)
            elif (
                element.name not in ["script", "style", "template"]
                and type(element) is not Comment
            ):
                if element.string:
                    if preformatted:
                        r.open_theme("preformatted")
                        r.add_text(element.string)
                        r.close_theme("preformatted")
                    else:
                        s = sanitize_string(element.string)
                        if len(s.strip()) > 0:
                            r.add_text(s)
                else:
                    for child in element.children:
                        recursive_render(child, indent=indent)

        # the real render_html hearth
        # We will transform the body into a "summary" (clean-up version)
        summary = None
        self.cleanlib[mode] = ""
        #If domain is whitelisted, we don’t clean anything
        domain = urllib.parse.urlparse(self.url).netloc.removeprefix("www.")
        if domain in self.redirects and self.redirects[domain] == "whitelisted":
            summary = body
            self.cleanlib[mode] += _("Full because %s is whitelisted")%domain
        # if mode full, we don’t clean anything
        elif mode in ["full", "full_links_only"]:
            summary = body
            self.cleanlib[mode] += _("Full as requested")
        # let’s try unmerdify but only for non-local pages
        elif not is_local(self.url) and load_UNMERDIFY(self.options):
            ftr = ftr_site_config=self.options["ftr_site_config"]
            # we want to unmerdify only if there’s a rule
            if unmerdify.is_unmerdifiable(self.url,ftr):
                ftr_config = unmerdify.get_config_file_for_url(self.url,ftr)
                try:
                    summary = unmerdify.unmerdify_html(body,url=self.url,\
                            ftr_site_config=ftr,NOCONF_FAIL=False)
                except Exception as e:
                    self.cleanlib[mode] += _("Unmerdify CRASH with %s "%ftr_config) + "- %s - "%e
                if not summary:
                    self.cleanlib[mode] += _("Unmerdify failed with %s - returns empty html "%ftr_config)
                else:
                    self.cleanlib[mode] += _("Unmerdify with %s "%ftr_config)
        if not summary:
            # if no summary from unmerdify, we try readability
            if self.HAS_READABILITY:
                try:
                    readable = Document(body)
                    summary = readable.summary()
                    self.cleanlib[mode] += _("Readability")
                except Exception as e:
                    summary = body
                    self.cleanlib[mode] += _("Full (Readability failed)") + "%s"%e
            else:
                summary = body
                self.cleanlib[mode] += _("Full (No readability installed)")
        soup = BeautifulSoup(summary, "html.parser")
        if soup:
            if soup.body:
                recursive_render(soup.body)
            else:
                recursive_render(soup)
        # inserting available feeds at the end of the page (if any)
        sublinks = self.get_subscribe_links()
        if len(sublinks) > 1:
            r.newparagraph()
            r.open_theme("subtitle")
            r.add_text("Available feeds: ")
            r.close_theme("subtitle")
            r.newparagraph()
        for s in sublinks[1:]:
            title = str(s[2])
            mime = str(s[1])
            # we remove the "application/" part of the mime
            if "/" in mime: mime = mime.split("/")[1]
            text = title + " (%s)"%mime
            url = str(s[0])
            links.append(url + " " + text)
            link_id = str(len(links) + startlinks)
            r.open_theme("link")
            r.add_text("%s [%s]" %(text,link_id))
            r.close_theme("link")
            r.newline()
        return r.get_final(), links

## Now the custom renderers
class XkcdRenderer(HtmlRenderer):
    def printgemtext(self,source):
        if source:
            gemtext_renderer = GemtextRenderer("",self.url)
            final,links = gemtext_renderer.render(source)
            print(final)

    def has_direct_display(self):
        return _RENDER_IMAGE

    def get_xkcd_number(self):
        path = urllib.parse.urlparse(self.url).path
        #We strip the leading "/" to avoid empty elements in splitted
        splitted = path.strip("/").split("/")
        # Custom renderer only works for pure comics which have alphanumeric paths 
        return splitted[0]

    #Custom renderer should return false when they can’t handle a specific content
    #This allow fallback to normal html renderer
    def is_valid(self):
        return self.get_xkcd_number().isalnum()

    def get_images(self, mode="readable"):
        img_url,img_path,alttext,title = self.xkcd_extract()
        return [img_url]

    def get_links(self,mode="readable"):
        img_url,img_path,alttext,title = self.xkcd_extract()
        links = super().get_links(mode=mode)
        if img_url not in links:
            links.append(img_url)
        return links

    #return [image_url,image_path, image_alt_text,image_title]
    def xkcd_extract(self):
        if self.has_soup():
            comic_div = self.soup.find("div",{"id":"comic"})
            if comic_div:
                img_element = comic_div.find("img")
                src=img_element.get("src")
                if src.startswith("//"):
                    scheme = urllib.parse.urlparse(self.url).scheme
                    img_url = scheme + ":" + src
                else:
                    img_url = src
                img_path = netcache.get_cache_path(img_url)
                alttext=img_element.get("title")
                title=img_element.get("alt")
                return img_url,img_path,alttext,title
        return None,None,None,None

    def display(self, mode=None, directdisplay=False):
        info = "  (XKCD #%s)"%self.get_xkcd_number()
        wtitle = self.get_formatted_title(linksnbr=False)
        if not directdisplay:
            body = wtitle + "\n" + self.get_body(mode=mode)
            return body
        else:
            print(wtitle)
            self.printgemtext("# "+self.get_title() + info)
            img_url,img_path,alttext,title = self.xkcd_extract()
            #now displaying
            if img_path and netcache.is_cache_valid(img_url):
                terminal_image(img_path)
            elif not self.DO_HTML:
                self.printgemtext(_("\n> Please install python-bs4 to parse HTML"))
            else:
                self.printgemtext(_("\n> Picture not in cache. Please reload this page.\n"))
            self.printgemtext(alttext)
            return True


# Mapping mimetypes with renderers
# (any content with a mimetype text/* not listed here will be rendered with as GemText)
_FORMAT_RENDERERS = {
    "text/gemini": GemtextRenderer,
    "text/html": HtmlRenderer,
    "application/xhtml+xml": HtmlRenderer,
    "text/xml": FeedRenderer,
    "text/plain": PlaintextRenderer,
    "application/xml": FeedRenderer,
    "application/rss+xml": FeedRenderer,
    "application/atom+xml": FeedRenderer,
    "text/gopher": GopherRenderer,
    "image/*": ImageRenderer,
    "application/javascript": HtmlRenderer,
    "application/json": HtmlRenderer,
    "text/empty": EmptyRenderer,
    "message/news": GemtextRenderer,
    "message/rfc822": GemtextRenderer,
    "application/pgp-keys": PlaintextRenderer,
    "application/pgp-signature": PlaintextRenderer,
    "text/netcache_ftp_index": FtpRenderer,
}

_CUSTOM_RENDERERS = {
        "xkcd.com": XkcdRenderer,
        }


def get_mime(path, url=None):
    # Beware, this one is really a shady ad-hoc function
    if not path:
        return None
    # If the file is empty, simply returns it
    elif os.path.exists(path) and os.stat(path).st_size == 0:
        return "text/empty"
    # nasty hack!
    elif os.path.exists(path) and path.endswith("_netcache_ftp_index.txt"):
        with open(path, 'r') as f:
            for line in f:
                if "netcache.CurlError" in line:
                    return "text/gemini"
        return "text/netcache_ftp_index"
    elif url and url.startswith("gopher://"):
        # special case for gopher
        mime = get_gopher_mime(url)
    elif path.startswith("mailto:"):
        mime = "mailto"
    elif os.path.isdir(path):
        mime = "Local Folder"
    elif path.endswith(".gmi") or path.endswith(".gemini"):
        mime = "text/gemini"
    elif path.endswith("gophermap"):
        mime = "text/gopher"
    elif CMDS["file"]:
        mime = run(CMDS["file"] + " -b --mime-type %s", parameter=path).strip()
        mime2, encoding = mimetypes.guess_type(path, strict=False)
        # If we hesitate between html and xml, takes the xml one
        # because the FeedRendered fallback to HtmlRenderer
        if mime2 and mime != mime2 and "html" in mime and "xml" in mime2:
            mime = "text/xml"
        # We will also check if the first line starts with <rss
        elif not mime2 and "html" in mime:
            if path and os.path.exists(path):
                firstline = None
                # Avoid crash from non-unicode charset
                with open(path, "rb") as f:
                    firstline = f.readline()
                    f.close()
                if firstline.startswith(b"<rss"):
                    mime = "text/xml"
                else:
                    mime = "text/html"
            else:
                mime = "text/html"
        # If it’s a xml file, consider it as such, regardless of what file thinks
        elif path.endswith(".xml"):
            mime = "text/xml"
        # If it doesn’t contain .svg, it is probably an xml, not a SVG file
        elif "svg" in mime and not ".svg" in path: #path.endswith(".svg"):
            mime = "text/xml"
        # Some xml/html document are considered as octet-stream
        if mime == "application/octet-stream":
            mime = "text/xml"
    else:
        mime, encoding = mimetypes.guess_type(path, strict=False)
    # gmi Mimetype is not recognized yet
    if not mime and not CMDS["file"]:
        print(_('Cannot guess the mime type of the file. Please install "file".'))
    if mime.startswith("text") and mime not in _FORMAT_RENDERERS:
        if mime2 and mime2 in _FORMAT_RENDERERS:
            mime = mime2
        else:
            # by default, we consider it’s gemini except for html
            mime = "text/gemini"
    # file doesn’t recognise gemtext. It should be the default renderer.
    # the only case were it doesn’t make sense is if the file is .txt
    if mime == "text/plain" and not path.endswith(".txt"):
        mime = "text/gemini"
    return mime


def renderer_from_file(path, url=None, theme=None, redirectlist={}, **kwargs):
    if not path:
        return None
    mime = get_mime(path, url=url)
    if not url:
        url = path
    if os.path.exists(path):
        if mime.startswith("text/") or mime in _FORMAT_RENDERERS:
            # first, we try to open strict UTF-8
            try:
                with open(path, errors="strict") as f:
                    content = f.read()
            except:
                #if not utf-8, we try charset
                if load_CHARSET():
                    content = str(from_path(path).best())
                else:
                #if everything else fails, we ignore errors
                    with open(path, errors="ignore") as f:
                        content = f.read()
        else:
            content = path
        toreturn = set_renderer(content, url, mime, theme=theme, \
                                redirectlist=redirectlist,**kwargs)
    else:
        toreturn = None
    return toreturn


def set_renderer(content, url, mime, theme=None, redirectlist={}, **kwargs):
    renderer = None
    if mime == "Local Folder":
        renderer = FolderRenderer("", url, datadir=xdg("data"))
        if theme:
            renderer.set_theme(theme)
        return renderer
    # First, we check for a custom renderer based on url
    if url:
        netloc = urllib.parse.urlparse(url).netloc
        is_http = urllib.parse.urlparse(url).scheme in ["http","https"]
        #custom renderer are only for http/https, right?
        if is_http and netloc and netloc in _CUSTOM_RENDERERS:
            func = _CUSTOM_RENDERERS[netloc]
            renderer = func(content, url,**kwargs)
    if not renderer or not renderer.is_valid():
        mime_to_use = []
        for m in _FORMAT_RENDERERS:
            if fnmatch.fnmatch(mime, m):
                mime_to_use.append(m)
        while len(mime_to_use) > 0 and (not renderer or not renderer.is_valid()):
            current_mime = mime_to_use.pop(0)
            func = _FORMAT_RENDERERS[current_mime]
            if current_mime.startswith("text"):
                renderer = func(content, url,**kwargs)
                # We double check if the renderer is correct.
                # If not, we fallback to html
                # (this is currently only for XHTML, often being
                # mislabelled as xml thus RSS feeds)
                if not renderer.is_valid():
                    func = _FORMAT_RENDERERS["text/html"]
                    # print("Set (fallback)RENDERER to html instead of %s"%mime)
                    renderer = func(content, url,**kwargs)
            else:
                # TODO: check this code and then remove one if.
                # we don’t parse text, we give the file to the renderer
                renderer = func(content, url,**kwargs)
                if not renderer.is_valid():
                    renderer = None
    #We have not found a renderer. Use a fake one.
    if not renderer:
        renderer = FakeRenderer("",url,**kwargs)
        renderer.set_mime(mime)
    if renderer:
        if theme:
            renderer.set_theme(theme)
        if redirectlist:
            renderer.set_redirects(redirectlist)
    return renderer


# This function should be removed and replaced by a set_renderer()/r.display()
def render(input, path=None, format="auto", mime=None, url=None, mode=None, linkmode="none"):
    if not url:
        url = ""
    else:
        url = url[0]
    if format == "gemtext":
        r = GemtextRenderer(input, url)
    elif format == "html":
        r = HtmlRenderer(input, url)
    elif format == "feed":
        r = FeedRenderer(input, url)
    elif format == "gopher":
        r = GopherRenderer(input, url)
    elif format == "image":
        r = ImageRenderer(input, url)
    elif format == "folder":
        r = FolderRenderer(input, url)
    elif format in ["plaintext", "text"]:
        r = PlaintextRenderer(input, url)
    else:
        if not mime and path:
            r = renderer_from_file(path, url)
        else:
            r = set_renderer(input, url, mime)
    if r:
        r.options["linkmode"] = linkmode
        r.display(directdisplay=True, mode=mode)
    else:
        print(_("Could not render %s") % input)


def main():
    descri = _(
        "ansicat is a terminal rendering tool that will render multiple formats (HTML, "
        "Gemtext, RSS, Gophermap, Image) into ANSI text and colors.\n"
        "When used on a file, ansicat will try to autodetect the format. When used with "
        "standard input, the format must be manually specified.\n"
        "If the content contains links, the original URL of the content can be specified "
        "in order to correctly modify relatives links."
    )
    parser = argparse.ArgumentParser(prog="ansicat", description=descri)
    parser.add_argument(
        "--format",
        choices=[
            "auto",
            "gemtext",
            "html",
            "feed",
            "gopher",
            "image",
            "folder",
            "text",
            "plaintext",
        ],
        help=_("Renderer to use. Available: auto, gemtext, html, feed, gopher, image, folder, plaintext"),
    )
    parser.add_argument("--mime", help=_("Mime of the content to parse"))
    ## The argument needs to be a path to a file. If none, then stdin is used which allows
    ## to pipe text directly into ansirenderer
    parser.add_argument(
        "--url", metavar="URL", nargs="*", help=_("Original URL of the content")
    )
    parser.add_argument(
        "--mode",
        metavar="MODE",
        help=_(
            "Which mode should be used to render: normal (default), full or source. "
            "With HTML, the normal mode try to extract the article."
        ),
    )
    parser.add_argument(
        "--linkmode",
        choices=[
            "none",
            "end",
        ],
        help=_("Which mode should be used to render links: none (default) or end"),
    )
    parser.add_argument(
        "content",
        metavar="INPUT",
        nargs="*",
        type=argparse.FileType("r"),
        default=sys.stdin,
        help=_("Path to the text to render (default to stdin)"),
    )
    args = parser.parse_args()
    # Detect if we are running interactively or in a pipe
    if sys.stdin.isatty():
        # we are interactive, not in stdin, we can have multiple files as input
        if isinstance(args.content, list):
            for f in args.content:
                path = os.path.abspath(f.name)
                try:
                    content = f.read()
                except UnicodeDecodeError:
                    content = f
                render(
                    content,
                    path=path,
                    format=args.format,
                    url=args.url,
                    mime=args.mime,
                    mode=args.mode,
                    linkmode=args.linkmode,
                )
        else:
            print(_("Ansicat needs at least one file as an argument"))
    else:
        # we are in stdin
        if not args.format and not args.mime:
            print(_("Format or mime should be specified when running with stdin"))
        else:
            render(
                args.content.read(),
                path=None,
                format=args.format,
                url=args.url,
                mime=args.mime,
                mode=args.mode,
                linkmode=args.linkmode,
            )


if __name__ == "__main__":
    main()
