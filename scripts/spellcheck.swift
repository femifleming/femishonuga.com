#!/usr/bin/env swift
// Spelling + grammar checker for the site.
//
// Spelling uses the macOS built-in spellchecker. Grammar uses LanguageTool
// (`brew install languagetool`) when it's installed, running locally on this
// computer, and falls back to the macOS grammar checker when it isn't.
// Nothing is sent over the internet.
//
// Usage (from the site folder):
//   swift scripts/spellcheck.swift                   check every .html page
//   swift scripts/spellcheck.swift wiki/akira.html   check specific pages / folders
//   swift scripts/spellcheck.swift --fix-names       capitalize lowercase names (january -> January)
//   swift scripts/spellcheck.swift --fix-chars       repair broken characters (boundariesÐthe -> boundaries—the)
//   swift scripts/spellcheck.swift --fix             both of the above
//   swift scripts/spellcheck.swift --spelling        spelling only (skip grammar)
//   swift scripts/spellcheck.swift --words           list unknown words + counts,
//                                                    handy for filling the ignore list
//   swift scripts/spellcheck.swift --apple-grammar   use the macOS grammar checker, not LanguageTool
//   swift scripts/spellcheck.swift --no-names        don't flag lowercase names
//   swift scripts/spellcheck.swift --caps            also flag lowercase sentence starts / "i"
//
// The --fix options edit the pages; review with `git diff` before committing.
//
// scripts/spellcheck-ignore.txt holds words to accept (names, slang, made-up
// words), one per line. Write a name capitalized there ("Oliveros") and it must
// be capitalized on the site; write it lowercase ("sadnoise") and any
// capitalization is fine. A line like `rule:PASSIVE_VOICE` turns off a
// LanguageTool rule (the rule id is shown next to each grammar issue).
//
// The wiki <nav> sidebar and the sitemap tree that wiki/build.py generates are
// never checked or changed: they stay lowercase. Names on the pages in
// KEEP_LOWERCASE_PATHS (the discography's titles) stay lowercase too.

import AppKit

// ---------------------------------------------------------------- settings

let SKIP_PATHS = [
    "tree.html",          // generated file listing
    "images/tree.html",   // generated file listing
    "wiki/_template.html",
    "archive/",
    "dist/",
]

// Pages where lowercase names are on purpose (track/album titles): names aren't flagged or fixed.
let KEEP_LOWERCASE_PATHS = [
    "wiki/discog.html",
]

// Content inside these tags is never checked or changed.
let SKIP_CONTENT_TAGS: Set<String> = ["script", "style", "code", "pre", "svg", "noscript", "textarea", "nav"]

// The page tree wiki/build.py writes into the sitemap (lowercase lexicon labels).
let SITEMAP_START = "<!-- sitemap:"
let SITEMAP_END = "<!-- /sitemap -->"

// These tags break text into separate blocks (so grammar doesn't run across them).
let BLOCK_TAGS: Set<String> = [
    "p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "th",
    "table", "section", "article", "header", "footer", "main", "aside", "blockquote", "hr",
    "title", "figure", "figcaption", "dt", "dd", "dl", "button", "option", "select", "marquee",
    "img", "body", "head", "html", "iframe", "video", "audio", "form", "label", "summary", "details",
]

// LanguageTool: where the local server runs, and rules that don't fit this site.
let LT_PORT = 8081
let LT_DISABLED_RULES = [
    "MORFOLOGIK_RULE_EN_US",      // spelling: handled by the macOS checker + ignore list
    "WHITESPACE_RULE", "COMMA_PARENTHESIS_WHITESPACE", "SENTENCE_WHITESPACE",
    "EN_UNPAIRED_BRACKETS", "EN_UNPAIRED_QUOTES", "PUNCTUATION_PARAGRAPH_END",
]
let LT_DISABLED_CATEGORIES = ["TYPOGRAPHY"]           // quote/dash style
let LT_CASING_CATEGORY = "CASING"                     // off unless --caps (site is lowercase on purpose)

// ---------------------------------------------------------------- args

var wantGrammar = true
var wordsMode = false
var wantCaps = false
var wantNames = true
var fixNames = false
var fixChars = false
var appleGrammar = false
var targets: [String] = []
for arg in CommandLine.arguments.dropFirst() {
    switch arg {
    case "--spelling": wantGrammar = false
    case "--words": wordsMode = true; wantGrammar = false
    case "--caps": wantCaps = true
    case "--no-names": wantNames = false
    case "--fix-names": fixNames = true
    case "--fix-chars": fixChars = true
    case "--fix": fixNames = true; fixChars = true
    case "--apple-grammar": appleGrammar = true
    case "-h", "--help":
        print("usage: swift scripts/spellcheck.swift [--fix] [--fix-names] [--fix-chars] [--spelling] [--words] [--apple-grammar] [--no-names] [--caps] [files or folders...]")
        exit(0)
    default: targets.append(arg)
    }
}

let fm = FileManager.default
let scriptDir = URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent()
let siteRoot = scriptDir.deletingLastPathComponent().standardizedFileURL
fm.changeCurrentDirectoryPath(siteRoot.path)

func warn(_ s: String) { FileHandle.standardError.write((s + "\n").data(using: .utf8)!) }

// ---------------------------------------------------------------- ignore list

let ignoreFile = scriptDir.appendingPathComponent("spellcheck-ignore.txt")
var ignored = Set<String>()              // lowercase entries: any capitalization is fine
var properNames: [String: String] = [:]  // capitalized entries: lowercased -> required spelling
var ignoredRules: [String] = []          // rule:ID lines
if let text = try? String(contentsOf: ignoreFile, encoding: .utf8) {
    for raw in text.split(whereSeparator: \.isNewline) {
        let w = raw.trimmingCharacters(in: .whitespaces)
        if w.isEmpty || w.hasPrefix("#") { continue }
        if w.hasPrefix("rule:") { ignoredRules.append(String(w.dropFirst(5))); continue }
        if w != w.lowercased() { properNames[w.lowercased()] = w } else { ignored.insert(w) }
    }
}

// ---------------------------------------------------------------- find files

func isSkipped(_ path: String) -> Bool {
    SKIP_PATHS.contains { $0.hasSuffix("/") ? path.hasPrefix($0) : path == $0 }
}

func htmlFiles(under dir: String) -> [String] {
    guard let e = fm.enumerator(atPath: dir) else { return [] }
    var out: [String] = []
    for case let rel as String in e {
        let path = dir == "." ? rel : "\(dir)/\(rel)"
        if path.split(separator: "/").contains(where: { $0.hasPrefix(".") }) { continue }
        if path.hasSuffix(".html") || path.hasSuffix(".htm") { out.append(path) }
    }
    return out
}

var files: [String] = []
if targets.isEmpty {
    files = htmlFiles(under: ".").filter { !isSkipped($0) }
} else {
    for t in targets {
        var isDir: ObjCBool = false
        guard fm.fileExists(atPath: t, isDirectory: &isDir) else { warn("not found: \(t)"); continue }
        files += isDir.boolValue ? htmlFiles(under: t.hasSuffix("/") ? String(t.dropLast()) : t) : [t]
    }
}
files.sort()

// ---------------------------------------------------------------- HTML -> text

let ENTITIES: [String: String] = [
    "amp": "&", "lt": "<", "gt": ">", "quot": "\"", "apos": "'", "nbsp": " ",
    "mdash": "—", "ndash": "–", "hellip": "…", "rsquo": "’", "lsquo": "‘",
    "ldquo": "“", "rdquo": "”", "copy": "©", "reg": "®", "trade": "™", "middot": "·",
    "bull": "•", "deg": "°", "times": "×", "eacute": "é", "egrave": "è",
]

struct Extracted {
    var text = ""
    var utf16Count = 0
    var marks: [(offset: Int, line: Int)] = []  // text offset -> source line

    mutating func append(_ s: String, line: Int) {
        if marks.last?.line != line { marks.append((utf16Count, line)) }
        text += s
        utf16Count += s.utf16.count
    }
    mutating func breakBlock(line: Int) {
        if text.hasSuffix("\n\n") || text.isEmpty { return }
        while text.hasSuffix(" ") { text.removeLast(); utf16Count -= 1 }
        append(text.hasSuffix("\n") ? "\n" : "\n\n", line: line)
    }
    func line(at offset: Int) -> Int {
        var lo = 0, hi = marks.count - 1, best = 1
        while lo <= hi {
            let mid = (lo + hi) / 2
            if marks[mid].offset <= offset { best = marks[mid].line; lo = mid + 1 } else { hi = mid - 1 }
        }
        return best
    }
}

func extract(_ src: String) -> Extracted {
    let c = Array(src)
    var out = Extracted()
    var i = 0, line = 1
    var pendingSpace = false

    func starts(_ s: String, at j: Int) -> Bool {
        var k = j
        for ch in s {
            guard k < c.count, c[k].lowercased() == String(ch) else { return false }
            k += 1
        }
        return true
    }
    // advance i to just past `end`, counting newlines
    func skip(to end: String) {
        while i < c.count && !starts(end, at: i) { if c[i].isNewline { line += 1 }; i += 1 }
        i = min(c.count, i + end.count)
    }
    func emit(_ s: String) {
        if pendingSpace && !out.text.hasSuffix("\n") && !out.text.isEmpty { out.append(" ", line: line) }
        pendingSpace = false
        out.append(s, line: line)
    }

    while i < c.count {
        let ch = c[i]
        if ch == "<" {
            if starts(SITEMAP_START, at: i) {
                skip(to: SITEMAP_END)
                out.breakBlock(line: line); pendingSpace = false
                continue
            }
            if starts("<!--", at: i) {
                // ends at "-->" or the malformed "--!>" (browsers accept both)
                i += 4
                while i < c.count && !starts("-->", at: i) && !starts("--!>", at: i) { if c[i].isNewline { line += 1 }; i += 1 }
                i = min(c.count, i + (starts("--!>", at: i) ? 4 : 3))
                continue
            }
            var j = i + 1
            var quote: Character? = nil
            var tagText = ""
            while j < c.count {
                let d = c[j]
                if let q = quote { if d == q { quote = nil } }
                else if d == "\"" || d == "'" { quote = d }
                else if d == ">" { break }
                if d.isNewline { line += 1 }
                tagText.append(d)
                j += 1
            }
            i = j + 1
            let closing = tagText.hasPrefix("/")
            let name = tagText.drop(while: { $0 == "/" || $0 == "!" })
                .prefix(while: { $0.isLetter || $0.isNumber }).lowercased()
            if !closing && SKIP_CONTENT_TAGS.contains(name) && !tagText.hasSuffix("/") {
                skip(to: "</\(name)")
                skip(to: ">")
                out.breakBlock(line: line); pendingSpace = false
            } else if BLOCK_TAGS.contains(name) {
                out.breakBlock(line: line); pendingSpace = false
            }
            continue
        }
        if ch == "&" {
            var j = i + 1, name = ""
            while j < c.count, j - i < 12, c[j] != ";", c[j].isLetter || c[j].isNumber || c[j] == "#" {
                name.append(c[j]); j += 1
            }
            if j < c.count, c[j] == ";" {
                var decoded: String? = ENTITIES[name]
                if name.hasPrefix("#") {
                    let num = name.dropFirst()
                    let code = num.lowercased().hasPrefix("x") ? UInt32(num.dropFirst(), radix: 16) : UInt32(num)
                    if let code, let sc = Unicode.Scalar(code) { decoded = String(Character(sc)) }
                }
                if let d = decoded {
                    if d == " " { pendingSpace = true } else { emit(d) }
                    i = j + 1
                    continue
                }
            }
        }
        if ch.isWhitespace && ch != "\u{200B}" {
            if ch.isNewline { line += 1 }
            pendingSpace = true
            i += 1
            continue
        }
        emit(String(ch))
        i += 1
    }
    return out
}

// ---------------------------------------------------------------- broken characters

// Text pasted from PDFs and mis-saved files leaves junk characters behind.
//  - PDF "Standard Encoding" read as Latin-1: in®nite -> infinite, boundariesÐthe -> boundaries—the
//  - UTF-8 read as Windows-1252: donâ€™t -> don’t, cafÃ© -> café
//  - invisible zero-width spaces
// `fixed == nil` means it's broken but can't be repaired automatically.
struct BrokenChar { let range: NSRange; let found: String; let fixed: String?; let why: String }

let PDF_FIXES: [(NSRegularExpression, String, String)] = [
    (try! NSRegularExpression(pattern: #"(?<=\p{L})®(?=\p{L})"#), "fi", "“fi” ligature from a PDF"),
    (try! NSRegularExpression(pattern: #"(?<=\p{L})¯(?=\p{L})"#), "fl", "“fl” ligature from a PDF"),
    (try! NSRegularExpression(pattern: #"(?<=[\p{Ll},;:)])Ð(?=[\p{Ll}(])"#), "—", "dash from a PDF"),
    (try! NSRegularExpression(pattern: #"(?<=[\p{Ll},;:)])±(?=[\p{Ll}(])"#), "–", "dash from a PDF"),
]
let MOJIBAKE = try! NSRegularExpression(pattern:
    #"[ÂÃÄÅâ][\x{80}-\x{BF}\x{152}\x{153}\x{160}\x{161}\x{178}\x{17D}\x{17E}\x{192}\x{2C6}\x{2DC}\x{2013}\x{2014}\x{2018}-\x{201E}\x{2020}-\x{2022}\x{2026}\x{2030}\x{2039}\x{203A}\x{20AC}\x{2122}]{1,3}"#)
let INVISIBLE = try! NSRegularExpression(pattern: #"[\x{200B}\x{FEFF}]"#)
let REPLACEMENT_CHAR = try! NSRegularExpression(pattern: #"\x{FFFD}"#)

// Windows-1252 bytes for the characters it puts in 0x80-0x9F.
let CP1252: [UInt32: UInt8] = [
    0x20AC: 0x80, 0x201A: 0x82, 0x0192: 0x83, 0x201E: 0x84, 0x2026: 0x85, 0x2020: 0x86, 0x2021: 0x87,
    0x02C6: 0x88, 0x2030: 0x89, 0x0160: 0x8A, 0x2039: 0x8B, 0x0152: 0x8C, 0x017D: 0x8E, 0x2018: 0x91,
    0x2019: 0x92, 0x201C: 0x93, 0x201D: 0x94, 0x2022: 0x95, 0x2013: 0x96, 0x2014: 0x97, 0x02DC: 0x98,
    0x2122: 0x99, 0x0161: 0x9A, 0x203A: 0x9B, 0x0153: 0x9C, 0x017E: 0x9E, 0x0178: 0x9F,
]
func undoMojibake(_ s: String) -> String? {
    var bytes: [UInt8] = []
    for u in s.unicodeScalars {
        if let b = CP1252[u.value] { bytes.append(b) } else if u.value < 0x100 { bytes.append(UInt8(u.value)) } else { return nil }
    }
    guard let fixed = String(bytes: bytes, encoding: .utf8), fixed != s else { return nil }
    return fixed
}

func brokenChars(in text: String) -> [BrokenChar] {
    let ns = text as NSString
    let all = NSRange(location: 0, length: ns.length)
    var out: [BrokenChar] = []
    for (re, fix, why) in PDF_FIXES {
        for m in re.matches(in: text, range: all) { out.append(BrokenChar(range: m.range, found: ns.substring(with: m.range), fixed: fix, why: why)) }
    }
    for m in MOJIBAKE.matches(in: text, range: all) {
        let found = ns.substring(with: m.range)
        if let fixed = undoMojibake(found) { out.append(BrokenChar(range: m.range, found: found, fixed: fixed, why: "mis-saved text encoding")) }
    }
    for m in INVISIBLE.matches(in: text, range: all) where m.range.location > 0 {
        out.append(BrokenChar(range: m.range, found: ns.substring(with: m.range), fixed: "", why: "invisible zero-width space"))
    }
    for m in REPLACEMENT_CHAR.matches(in: text, range: all) {
        out.append(BrokenChar(range: m.range, found: "�", fixed: nil, why: "lost character, fix by hand"))
    }
    return out.sorted { $0.range.location < $1.range.location }
}

// ---------------------------------------------------------------- LanguageTool

let LT_URL = "http://localhost:\(LT_PORT)"
var ltProcess: Process? = nil

func httpRequest(_ path: String, body: String? = nil, timeout: TimeInterval) -> Data? {
    var req = URLRequest(url: URL(string: LT_URL + path)!)
    req.timeoutInterval = timeout
    if let body {
        req.httpMethod = "POST"
        req.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        req.httpBody = body.data(using: .utf8)
    }
    let done = DispatchSemaphore(value: 0)
    var result: Data? = nil
    URLSession.shared.dataTask(with: req) { data, resp, _ in
        if (resp as? HTTPURLResponse)?.statusCode == 200 { result = data }
        done.signal()
    }.resume()
    done.wait()
    return result
}

func findExecutable(_ name: String) -> String? {
    let dirs = (ProcessInfo.processInfo.environment["PATH"] ?? "").split(separator: ":").map(String.init)
        + ["/opt/homebrew/bin", "/usr/local/bin"]
    return dirs.map { "\($0)/\(name)" }.first { fm.isExecutableFile(atPath: $0) }
}

// Use a LanguageTool server that's already running, or start one for this run.
func startLanguageTool() -> Bool {
    if httpRequest("/v2/languages", timeout: 2) != nil { return true }
    guard let server = findExecutable("languagetool-server") else { return false }
    let p = Process()
    p.executableURL = URL(fileURLWithPath: server)
    p.arguments = ["--port", String(LT_PORT)]
    p.standardOutput = FileHandle.nullDevice
    p.standardError = FileHandle.nullDevice
    do { try p.run() } catch { return false }
    ltProcess = p
    signal(SIGINT) { _ in ltProcess?.terminate(); exit(130) }
    warn("starting LanguageTool…")
    for _ in 0..<120 {
        if httpRequest("/v2/languages", timeout: 1) != nil { return true }
        if !p.isRunning { break }
        Thread.sleep(forTimeInterval: 0.5)
    }
    p.terminate(); ltProcess = nil
    return false
}

func formEncode(_ pairs: [(String, String)]) -> String {
    var allowed = CharacterSet(charactersIn: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~")
    return pairs.map { "\($0.0)=\($0.1.addingPercentEncoding(withAllowedCharacters: allowed) ?? "")" }.joined(separator: "&")
}

struct GrammarIssue { let range: NSRange; let message: String; let fixes: [String]; let rule: String }

func languageToolCheck(_ text: String) -> [GrammarIssue]? {
    var categories = LT_DISABLED_CATEGORIES
    if !wantCaps { categories.append(LT_CASING_CATEGORY) }
    let body = formEncode([
        ("language", "en-US"), ("text", text),
        ("disabledRules", (LT_DISABLED_RULES + ignoredRules + (wantCaps ? [] : ["I_LOWERCASE"])).joined(separator: ",")),
        ("disabledCategories", categories.joined(separator: ",")),
    ])
    guard let data = httpRequest("/v2/check", body: body, timeout: 300),
          let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
          let matches = json["matches"] as? [[String: Any]] else { return nil }
    return matches.compactMap { m in
        guard let off = m["offset"] as? Int, let len = m["length"] as? Int else { return nil }
        let fixes = (m["replacements"] as? [[String: Any]] ?? []).compactMap { $0["value"] as? String }
        let rule = (m["rule"] as? [String: Any])?["id"] as? String ?? ""
        return GrammarIssue(range: NSRange(location: off, length: len), message: m["message"] as? String ?? "", fixes: fixes, rule: rule)
    }
}

var useLanguageTool = false
if wantGrammar && !appleGrammar {
    useLanguageTool = startLanguageTool()
    if !useLanguageTool { warn("LanguageTool not found (brew install languagetool), using the macOS grammar checker.") }
}

// ---------------------------------------------------------------- checking helpers

let checker = NSSpellChecker.shared
checker.automaticallyIdentifiesLanguages = false
_ = checker.setLanguage("en")
let docTag = NSSpellChecker.uniqueSpellDocumentTag()

// Things that aren't really words: urls, filenames, handles, things with digits.
func looksLikeNonWord(_ w: String, context: String) -> Bool {
    if w.rangeOfCharacter(from: .decimalDigits) != nil { return true }
    if context.contains("_") || w.dropLast().contains(".") { return true }  // handles, file.names
    if context.contains("://") || context.contains("www.") || context.contains("@") { return true }
    if context.contains(".") && context.range(of: #"\.[a-z]{2,4}$"#, options: .regularExpression) != nil
        && !context.hasSuffix(".") { return true }  // foo.html, site.com
    return false
}

// The whitespace-delimited chunk around a range, used for context + url detection.
func surroundingToken(_ ns: NSString, _ r: NSRange) -> String {
    var s = r.location, e = r.location + r.length
    let ws = CharacterSet.whitespacesAndNewlines
    while s > 0, let u = Unicode.Scalar(ns.character(at: s - 1)), !ws.contains(u) { s -= 1 }
    while e < ns.length, let u = Unicode.Scalar(ns.character(at: e)), !ws.contains(u) { e += 1 }
    return ns.substring(with: NSRange(location: s, length: e - s))
}

func snippet(_ ns: NSString, _ r: NSRange, pad: Int = 30) -> String {
    let s = max(0, r.location - pad), e = min(ns.length, r.location + r.length + pad)
    var t = ns.substring(with: NSRange(location: s, length: e - s))
        .replacingOccurrences(of: "\n", with: " ")
    if s > 0 { t = "…" + t }
    if e < ns.length { t += "…" }
    return t
}

func overlaps(_ a: NSRange, _ b: NSRange) -> Bool {
    a.location < b.location + b.length && b.location < a.location + a.length
}

let useColor = isatty(1) != 0
func paint(_ s: String, _ code: String) -> String { useColor ? "\u{1B}[\(code)m\(s)\u{1B}[0m" : s }
func visible(_ s: String) -> String {
    s.unicodeScalars.map { $0.properties.isWhitespace || $0.value == 0x200B || $0.value == 0xFEFF
        ? String(format: "U+%04X", $0.value) : String($0) }.joined()
}

// ---------------------------------------------------------------- main loop

var totalSpelling = 0, totalGrammar = 0, totalNames = 0, totalChars = 0, filesWithIssues = 0
var nameFixes: [String: [(line: Int, word: String, proper: String)]] = [:]
var charFixFiles = Set<String>()
var unknownWords: [String: (count: Int, where: Set<String>)] = [:]

for file in files {
    guard let data = fm.contents(atPath: file) else { continue }
    let src = String(decoding: data, as: UTF8.self)
    let ex = extract(src)
    let ns = ex.text as NSString
    if ns.length == 0 { continue }
    var lines: [(line: Int, text: String)] = []
    func report(_ at: Int, _ kind: String, _ color: String, _ msg: String, _ r: NSRange) {
        lines.append((ex.line(at: at), "\(paint(kind.padding(toLength: 8, withPad: " ", startingAt: 0), color))  \(msg)\n        \(paint(snippet(ns, r), "2"))"))
    }

    // broken characters
    let broken = brokenChars(in: ex.text)
    if !wordsMode {
        for b in broken {
            let fix = b.fixed.map { $0.isEmpty ? "remove" : "‘\($0)’" } ?? "fix by hand"
            report(b.range.location, "char", "35", "\(paint(visible(b.found), "1"))  → \(fix)  (\(b.why))", b.range)
            totalChars += 1
            if b.fixed != nil { charFixFiles.insert(file) }
        }
    }

    // spelling (+ Apple grammar when LanguageTool isn't used)
    var types: NSTextCheckingTypes = NSTextCheckingResult.CheckingType.spelling.rawValue
    if wantGrammar && !useLanguageTool { types |= NSTextCheckingResult.CheckingType.grammar.rawValue }
    let results = checker.check(ex.text, range: NSRange(location: 0, length: ns.length), types: types,
                                options: nil, inSpellDocumentWithTag: docTag,
                                orthography: nil, wordCount: nil)

    for r in results {
        if r.resultType == .spelling {
            let word = ns.substring(with: r.range)
            let lower = word.lowercased()
            if looksLikeNonWord(word, context: surroundingToken(ns, r.range)) { continue }
            // part of a word with a broken character in it (in®nite): reported as "char"
            if broken.contains(where: { overlaps(NSRange(location: $0.range.location - 1, length: $0.range.length + 2), r.range) }) { continue }
            let guesses = checker.guesses(forWordRange: r.range, in: ex.text, language: "en",
                                          inSpellDocumentWithTag: docTag) ?? []
            // Names: a capitalized entry in the ignore list, or a lowercase word whose
            // capitalized form is a dictionary name and the checker's top suggestion
            // (january -> January, but not fromm -> Fromm).
            var proper: String? = properNames[lower]
            if proper == nil && !ignored.contains(lower) && word.count >= 3 {
                let capitalized = word.prefix(1).uppercased() + word.dropFirst()
                if capitalized != word && guesses.first == capitalized { proper = capitalized }
            }
            if let proper {
                if word == proper || word == word.uppercased() || !wantNames || wordsMode
                    || KEEP_LOWERCASE_PATHS.contains(file) { continue }
                report(r.range.location, "name", "34", "\(paint(word, "1"))  → \(proper)", r.range)
                nameFixes[file, default: []].append((ex.line(at: r.range.location), word, proper))
                totalNames += 1
                continue
            }
            if ignored.contains(lower) { continue }
            if wordsMode {
                var entry = unknownWords[lower] ?? (0, [])
                entry.count += 1; entry.where.insert(file)
                unknownWords[lower] = entry
                continue
            }
            let suggest = guesses.isEmpty ? "" : "  → " + guesses.prefix(3).joined(separator: ", ")
            report(r.range.location, "spelling", "31", "\(paint(word, "1"))\(suggest)", r.range)
            totalSpelling += 1
        } else if r.resultType == .grammar, let details = r.grammarDetails {
            for d in details {
                guard let sub = d["NSGrammarRange"] as? NSValue else { continue }
                let range = NSRange(location: r.range.location + sub.rangeValue.location, length: sub.rangeValue.length)
                let desc = (d["NSGrammarUserDescription"] as? String) ?? "possible grammar issue"
                let fixes = (d["NSGrammarCorrections"] as? [String]) ?? []
                let flagged = ns.substring(with: range)
                if !wantCaps {
                    let dl = desc.lowercased()
                    if dl.contains("capital") || dl.contains("uppercase") { continue }
                    if let f = fixes.first, f.lowercased() == flagged.lowercased() { continue }
                }
                if flagged.split(separator: " ").contains(where: { ignored.contains($0.lowercased()) }) { continue }
                let suggest = fixes.isEmpty ? "" : "  → " + fixes.prefix(3).joined(separator: ", ")
                report(range.location, "grammar", "33", "\(desc)\(suggest)", range)
                totalGrammar += 1
            }
        }
    }

    // LanguageTool grammar
    if useLanguageTool {
        if let issues = languageToolCheck(ex.text) {
            for g in issues {
                guard g.range.location + g.range.length <= ns.length else { continue }
                if broken.contains(where: { overlaps($0.range, g.range) }) { continue }
                let flagged = ns.substring(with: g.range)
                if flagged.split(separator: " ").contains(where: { ignored.contains($0.lowercased()) || properNames[$0.lowercased()] != nil }) { continue }
                let suggest = g.fixes.isEmpty ? "" : "  → " + g.fixes.prefix(3).map { $0.isEmpty ? "(remove)" : $0 }.joined(separator: ", ")
                report(g.range.location, "grammar", "33", "\(g.message)\(suggest)  \(paint("[\(g.rule)]", "2"))", g.range)
                totalGrammar += 1
            }
        } else {
            warn("LanguageTool couldn't check \(file)")
        }
    }

    // Wrong ordinal suffixes like "12st", "3th", "21th" (the spellchecker skips numbers).
    if !wordsMode, let ordinal = try? NSRegularExpression(pattern: #"\b(\d+)(st|nd|rd|th)\b"#, options: .caseInsensitive) {
        for m in ordinal.matches(in: ex.text, range: NSRange(location: 0, length: ns.length)) {
            guard let n = Int(ns.substring(with: m.range(at: 1))) else { continue }
            let used = ns.substring(with: m.range(at: 2)).lowercased()
            let right = (11...13).contains(n % 100) ? "th" : [1: "st", 2: "nd", 3: "rd"][n % 10] ?? "th"
            if used != right {
                report(m.range.location, "spelling", "31", "\(paint(ns.substring(with: m.range), "1"))  → \(n)\(right)", m.range)
                totalSpelling += 1
            }
        }
    }

    if !lines.isEmpty {
        filesWithIssues += 1
        print(paint(file, "1;4"))
        for l in lines.sorted(by: { $0.line < $1.line }) { print("  \(file):\(l.line)  \(l.text)") }
        print()
    }
}

ltProcess?.terminate()
ltProcess?.waitUntilExit()

if wordsMode {
    let sorted = unknownWords.sorted { $0.value.count != $1.value.count ? $0.value.count > $1.value.count : $0.key < $1.key }
    print("Unknown words (count, word, pages). Paste the real ones into scripts/spellcheck-ignore.txt:\n")
    for (w, v) in sorted {
        let pages = v.where.sorted().prefix(3).joined(separator: ", ") + (v.where.count > 3 ? ", …" : "")
        print(String(format: "%5d  %@", v.count, w.padding(toLength: 22, withPad: " ", startingAt: 0)) + "  \(pages)")
    }
    print("\n\(sorted.count) unknown words across \(files.count) pages.")
    exit(0)
}

// ---------------------------------------------------------------- fixing

let TAG_OR_COMMENT = try! NSRegularExpression(pattern: "<!--.*?--!?>|<[^>]*>", options: .dotMatchesLineSeparators)
let TAG_NAME = try! NSRegularExpression(pattern: #"^<(/?)([a-zA-Z][a-zA-Z0-9]*)"#)

// Walk a source file's text (never tags/comments, never the wiki <nav>, the
// generated sitemap, or <script>/<style>/<code>/<pre>), letting `edit` rewrite
// each piece of text. `line` is the 1-based source line the piece starts on.
func rewriteText(in file: String, _ edit: (_ text: String, _ line: Int) -> (String, Int)) -> Int {
    guard let src = try? String(contentsOfFile: file, encoding: .utf8) else { return 0 }
    let ns = src as NSString
    var out = "", pos = 0, line = 1, changed = 0
    func keep(upTo end: Int) {  // copy unchanged
        let t = ns.substring(with: NSRange(location: pos, length: end - pos))
        out += t; line += t.filter(\.isNewline).count; pos = end
    }
    func text(upTo end: Int) {  // hand to `edit`
        let t = ns.substring(with: NSRange(location: pos, length: end - pos))
        let (new, n) = edit(t, line)
        out += new; changed += n; line += t.filter(\.isNewline).count; pos = end
    }
    // index just past `needle` (case-insensitive) at or after `from`, or end of file
    func after(_ needle: String, from: Int) -> Int {
        let r = ns.range(of: needle, options: .caseInsensitive, range: NSRange(location: from, length: ns.length - from))
        return r.location == NSNotFound ? ns.length : r.location + r.length
    }
    while pos < ns.length {
        guard let m = TAG_OR_COMMENT.firstMatch(in: src, range: NSRange(location: pos, length: ns.length - pos)) else { break }
        text(upTo: m.range.location)
        let t = ns.substring(with: m.range)
        if t.lowercased().hasPrefix(SITEMAP_START) {
            keep(upTo: after(SITEMAP_END, from: m.range.location))
        } else if let n = TAG_NAME.firstMatch(in: t, range: NSRange(location: 0, length: (t as NSString).length)),
                  n.range(at: 1).length == 0, !t.hasSuffix("/>"),
                  case let name = (t as NSString).substring(with: n.range(at: 2)).lowercased(),
                  SKIP_CONTENT_TAGS.contains(name) {
            // skip straight to the closing tag, whatever is inside (css like content: "<--")
            let close = after("</\(name)", from: m.range.location + m.range.length)
            keep(upTo: close < ns.length ? after(">", from: close) : ns.length)
        } else {
            keep(upTo: m.range.location + m.range.length)
        }
    }
    text(upTo: ns.length)
    if changed > 0 { try? out.write(toFile: file, atomically: true, encoding: .utf8) }
    return changed
}

// Repair broken characters everywhere they appear in a page's text.
let INVISIBLE_ENTITY = try! NSRegularExpression(pattern: "&#(8203|x200b|65279|xfeff);", options: .caseInsensitive)
func repairChars(in file: String) -> Int {
    rewriteText(in: file) { t, _ in
        let fixes = brokenChars(in: t).filter { $0.fixed != nil }
        let m = NSMutableString(string: t)
        for f in fixes.reversed() { m.replaceCharacters(in: f.range, with: f.fixed!) }
        let entities = INVISIBLE_ENTITY.replaceMatches(in: m, range: NSRange(location: 0, length: m.length), withTemplate: "")
        return (m as String, fixes.count + entities)
    }
}

// Capitalize flagged names on the line they were reported on.
func capitalizeNames(in file: String, _ fixes: [(line: Int, word: String, proper: String)]) -> Int {
    var byLine: [Int: [(NSRegularExpression, String)]] = [:]
    var seen = Set<String>()
    for f in fixes where seen.insert("\(f.line)|\(f.word)").inserted {
        let re = try! NSRegularExpression(pattern:
            #"(?<![\p{L}\p{N}_./@#&-])"# + NSRegularExpression.escapedPattern(for: f.word) + #"(?![\p{L}\p{N}_/@-])(?!\.\p{L})"#)
        byLine[f.line, default: []].append((re, f.proper))
    }
    return rewriteText(in: file) { t, startLine in
        // split the piece into its lines so each fix only touches its own line
        var n = 0
        let parts = t.components(separatedBy: "\n").enumerated().map { (i, part) -> String in
            var p = part
            for (re, proper) in byLine[startLine + i] ?? [] {
                let all = NSRange(location: 0, length: (p as NSString).length)
                n += re.numberOfMatches(in: p, range: all)
                p = re.stringByReplacingMatches(in: p, range: all, withTemplate: NSRegularExpression.escapedTemplate(for: proper))
            }
            return p
        }
        return (parts.joined(separator: "\n"), n)
    }
}

if fixChars {
    var changed = 0, changedFiles = 0
    for file in charFixFiles.sorted() {
        let n = repairChars(in: file)
        if n > 0 { changed += n; changedFiles += 1 }
    }
    print(paint("Repaired \(changed) broken character\(changed == 1 ? "" : "s") in \(changedFiles) page\(changedFiles == 1 ? "" : "s").", "1;35"))
}
if fixNames {
    var changed = 0, changedFiles = 0
    for (file, fixes) in nameFixes.sorted(by: { $0.key < $1.key }) {
        let n = capitalizeNames(in: file, fixes)
        if n > 0 { changed += n; changedFiles += 1 }
    }
    print(paint("Capitalized \(changed) name\(changed == 1 ? "" : "s") in \(changedFiles) page\(changedFiles == 1 ? "" : "s").", "1;34"))
}
if fixChars || fixNames { print("Review the changes with: git diff\n") }

let engine = !wantGrammar ? "" : useLanguageTool ? " (grammar: LanguageTool)" : " (grammar: macOS)"
print("Checked \(files.count) page\(files.count == 1 ? "" : "s")\(engine): \(totalSpelling) spelling, \(totalGrammar) grammar, \(totalNames) name, \(totalChars) broken-character issue\(totalChars == 1 ? "" : "s") in \(filesWithIssues) page\(filesWithIssues == 1 ? "" : "s").")
exit(totalSpelling + totalGrammar + (fixNames ? 0 : totalNames) + (fixChars ? 0 : totalChars) > 0 ? 1 : 0)
