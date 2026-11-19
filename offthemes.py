#!/bin/python
colors = {
                "bold"   : ["1","22"],
                "faint"  : ["2","22"],
                "italic" : ["3","23"],
                "underline": ["4","24"],
                "black"   : ["30","39"],
                "red"    : ["31","39"],
                "green"    : ["32","39"],
                "yellow" : ["33","39"],
                "blue"   : ["34","39"],
                "purple"   : ["35","39"],
                "cyan"   : ["36","39"],
                "white"   : ["37","39"],
                "background_black"   : ["40","49"],
                "background_red"    : ["41","49"],
                "background_green"    : ["42","49"],
                "background_yellow" : ["43","49"],
                "background_blue"   : ["44","49"],
                "background_purple"   : ["45","49"],
                "background_cyan"   : ["46","49"],
                "background_white"   : ["47","49"],
                "bright_black"   : ["90","39"],
                "bright_red"    : ["91","39"],
                "bright_green"    : ["92","39"],
                "bright_yellow" : ["93","39"],
                "bright_blue"   : ["94","39"],
                "bright_purple"   : ["95","39"],
                "bright_cyan"   : ["96","39"],
                "bright_white"   : ["97","39"],
           }

table_styles = {
        "ascii": {
                "t" :      "+-++",
                "s" :      "+-++",
                "b" :      "+-++",
                "m" :      "| ||",
                "padsize": 1, 
        },

        "unicode": {
                "t" :      "┌─┬┐",
                "s" :      "├─┼┤",
                "b" :      "└─┴┘",
                "m" :      "│ ││",
                "padsize": 0, 
        },

        "unicode_rounded": {
                "t" :      "╭─┬╮",
                "s" :      "├─┼┤",
                "b" :      "╰─┴╯",
                "m" :      "│ ││",
                "padsize": 0, 
        },

        "dots": {
                "t" :      "....",
                "s" :      ":.::",
                "b" :      ":.::",
                "m" :      ": ::",
                "padsize": 1, 
        },

        "compact": {
                "t" :      "",          # empty means no top row (s and m must not be empty)
                "s" :      "-- -",
                "b" :      "",
                "m" :      "    ",
                "padsize": 1, 
        }
}


offpunk1 = {
                "window_title" :    ["red","bold"],
                "window_subtitle" : ["red","faint"],
                "title" :           ["blue","bold","underline"],
                "subtitle" :        ["blue"],
                "subsubtitle" :     ["blue","faint"], #fallback to subtitle if none
                "link"  :           ["blue","faint"],
                "new_link":         ["bold"],
                "blocked_link":     ["red","faint"],
                "oneline_link":     [],     #for gopher/gemini. fallback to link if none
                "image_link" :      ["yellow","faint"],
                "preformatted":     ["faint"],
                "blockquote" :      ["italic"],
                "prompt_on" :       ["yellow"],
                "prompt_off" :      ["green"],

                "window_title_protocol_gemini": ["blue"],
                "window_title_protocol_local": ["red"],
                "window_title_protocol_https": ["yellow"],
                "window_title_protocol_http": ["yellow"],
                "window_title_protocol_ftp": ["blue"],
                "window_title_protocol_gopher": ["blue","faint"],
                "window_title_protocol_finger": ["blue","faint"],
                "window_title_protocol_spartan": ["blue","faint"],

                "_table_style":      "unicode",
             }  

yellow = {
                "window_title" :    ["red","bold"],
                "window_subtitle" : ["red","faint"],
                "title" :           ["yellow","bold","underline"],
                "subtitle" :        ["yellow","bold"],
                "subsubtitle" :     ["yellow","faint","underline"], #fallback to subtitle if none
                "link"  :           ["yellow","faint"],
                "new_link":         ["bold"],
                "blocked_link":     ["red","faint"],
                "oneline_link":     ["white"],     #for gopher/gemini. fallback to link if none
                "image_link" :      ["yellow","italic","faint"],
                "preformatted":     ["faint"],
                "blockquote" :      ["italic"],
                "prompt_on" :       ["green","bold"],
                "prompt_off" :      ["red","bold"],

                "window_title_protocol_gemini": ["yellow"],
                "window_title_protocol_local": ["red"],
                "window_title_protocol_https": ["yellow","faint"],
                "window_title_protocol_http": ["yellow","faint"],
                "window_title_protocol_ftp": ["yellow"],
                "window_title_protocol_gopher": ["yellow"],
                "window_title_protocol_finger": ["yellow"],
                "window_title_protocol_spartan": ["yellow"],

                "_table_style":      "unicode",
        }


cyan =   {
                "window_title" :    ["blue","bold"],
                "window_subtitle" : ["blue","faint"],
                "title" :           ["cyan","bold","underline"],
                "subtitle" :        ["cyan","bold"],
                "subsubtitle" :     ["cyan","faint","underline"], #fallback to subtitle if none
                "link"  :           ["cyan",],
                "new_link":         ["bold"],
                "blocked_link":     ["red","faint"],
                "oneline_link":     ["white"],     #for gopher/gemini. fallback to link if none
                "image_link" :      ["blue","italic","faint"],
                "preformatted":     ["faint"],
                "blockquote" :      ["italic"],
                "prompt_on" :       ["green","bold"],
                "prompt_off" :      ["blue","bold"],

                "window_title_protocol_gemini": ["cyan","bold"],
                "window_title_protocol_local": ["blue","faint"],
                "window_title_protocol_https": ["yellow"],
                "window_title_protocol_http": ["yellow"],
                "window_title_protocol_ftp": ["cyan","bold"],
                "window_title_protocol_gopher": ["cyan","bold"],
                "window_title_protocol_finger": ["cyan","bold"],
                "window_title_protocol_spartan": ["cyan","bold"],

                "_table_style":      "unicode",
        }

bw =   {
                "window_title" :    ["background_white", "black","bold"],
                "window_subtitle" : ["background_white", "black","faint"],
                "title" :           ["bold","underline"],
                "subtitle" :        ["bold"],
                "subsubtitle" :     ["faint","underline"], #fallback to subtitle if none
                "link"  :           ["bold",],
                "new_link":         ["bold"],
                "blocked_link":     ["faint"],
                "oneline_link":     [],     #for gopher/gemini. fallback to link if none
                "image_link" :      ["italic","faint"],
                "preformatted":     ["faint"],
                "blockquote" :      ["italic"],
                "prompt_on" :       ["bold"],
                "prompt_off" :      ["faint"],

                "window_title_protocol_gemini": ["background_white", "black"],
                "window_title_protocol_local": ["background_white", "black","faint"],
                "window_title_protocol_https" : ["background_white", "black", "faint"],
                "window_title_protocol_http" : ["background_white", "black", "faint"],
                "window_title_protocol_ftp" : ["background_white", "black"],
                "window_title_protocol_gopher" : ["background_white", "black"],
                "window_title_protocol_finger" : ["background_white", "black"],
                "window_title_protocol_spartan" : ["background_white", "black"],

                "_table_style":      "ascii",
        }

_test = offpunk1.copy()
_test["_table_style"] = "ascii"        # note: used for unit tests

themes = {"offpunk1":offpunk1,"yellow":yellow, "cyan":cyan, "bw": bw}
default = offpunk1
