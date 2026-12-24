// desk: lets an agent see and use one Mac app at a time. See `usage`.
// Reading and `press` go through Accessibility and never take the mouse.
// Real clicks and keys wait for the person to be away, and stop if they come back.
import AppKit
import ApplicationServices

let usage = """
desk <command> <app> [arguments]     (app is the full name, e.g. "Microsoft Word")

Never take the mouse or keyboard:
  windows <app>                      window titles, sizes and which one is main
  menus <app> [menu]                 every menu bar item with its shortcut ("-" = disabled)
  tree <app> [depth] [text]          controls of the main window, with positions; text filters
  press <app> <label> [nth]          press the control with exactly this label
  pick <app> <Menu > Item > Item>    choose a menu bar item
  shot <app> <file.png>              picture of each window, 1 pixel = 1 click unit
                                     (more windows are saved as file-2.png and so on)

Take the mouse for a moment (wait until the person has been away for a minute):
  run <app>                          steps from standard input, one per line, in one go:
    click X Y | double X Y | triple X Y | right X Y      from the main window's top left
    move X Y | drag X1 Y1 X2 Y2 | scroll X Y LINES
    with cmd+shift click X Y                             holds keys during the step
    key cmd+shift+z | type any text | wait SECONDS
    menu                                                 print the open right-click menu
    shot file.png | press Label | tree [depth] [text]

Environment:
  DESK_APPS     comma-separated apps this agent may touch (required)
  DESK_WINDOW   the main window's title must match this pattern, or nothing is touched
"""

func fail(_ message: String) -> Never { FileHandle.standardError.write(Data("desk: \(message)\n".utf8)); exit(1) }
let args = Array(CommandLine.arguments.dropFirst())
guard args.count >= 2, args[0] != "help" else { print(usage); exit(args.first == "help" ? 0 : 1) }
let env = ProcessInfo.processInfo.environment
let allowed = (env["DESK_APPS"] ?? "").split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }
guard allowed.contains(args[1]) else { fail("\(args[1]) is not in DESK_APPS") }
guard AXIsProcessTrusted() else { fail("allow the terminal under Privacy & Security > Accessibility") }
guard let app = NSWorkspace.shared.runningApplications.first(where: { $0.localizedName == args[1] && $0.activationPolicy == .regular })
else { fail("\(args[1]) is not running") }
let pid = app.processIdentifier
let root = AXUIElementCreateApplication(pid)
AXUIElementSetMessagingTimeout(root, 5)

// MARK: Reading

func get(_ e: AXUIElement, _ name: String) -> CFTypeRef? {
  var v: CFTypeRef?
  return AXUIElementCopyAttributeValue(e, name as CFString, &v) == .success ? v : nil
}
func text(_ e: AXUIElement, _ name: String) -> String {
  if let s = get(e, name) as? String { return s.replacingOccurrences(of: "\n", with: " ") }
  if let n = get(e, name) as? NSNumber { return n.stringValue }
  return ""
}
func kids(_ e: AXUIElement) -> [AXUIElement] { get(e, kAXChildrenAttribute) as? [AXUIElement] ?? [] }
func element(_ v: CFTypeRef?) -> AXUIElement? {
  guard let v, CFGetTypeID(v) == AXUIElementGetTypeID() else { return nil }
  return (v as! AXUIElement)
}
func frame(_ e: AXUIElement) -> CGRect? {
  guard let p = get(e, kAXPositionAttribute), let s = get(e, kAXSizeAttribute) else { return nil }
  var point = CGPoint.zero, size = CGSize.zero
  AXValueGetValue(p as! AXValue, .cgPoint, &point); AXValueGetValue(s as! AXValue, .cgSize, &size)
  return CGRect(origin: point, size: size)
}
func role(_ e: AXUIElement) -> String { text(e, kAXRoleAttribute) }
func label(_ e: AXUIElement) -> String {
  for name in [kAXTitleAttribute, kAXDescriptionAttribute, kAXHelpAttribute] { let s = text(e, name); if !s.isEmpty { return s } }
  return ""
}
var mainWindow: AXUIElement? {
  element(get(root, kAXMainWindowAttribute)) ?? element(get(root, kAXFocusedWindowAttribute)) ?? (get(root, kAXWindowsAttribute) as? [AXUIElement])?.first
}
func guardedWindow() -> AXUIElement {
  guard let w = mainWindow else { fail("\(args[1]) has no window") }
  if let want = env["DESK_WINDOW"], text(w, kAXTitleAttribute).range(of: want, options: .regularExpression) == nil {
    fail("the main window is not one of yours (DESK_WINDOW), so nothing was touched")
  }
  return w
}
func windows() {
  let main = mainWindow
  for w in get(root, kAXWindowsAttribute) as? [AXUIElement] ?? [] {
    let f = frame(w) ?? .zero
    print("\(main.map { CFEqual($0, w) } == true ? "main " : "     ")\"\(text(w, kAXTitleAttribute))\" \(text(w, kAXSubroleAttribute)) \(Int(f.width))x\(Int(f.height))")
  }
}
func shortcut(_ e: AXUIElement) -> String {
  let key = text(e, "AXMenuItemCmdChar"), glyph = (get(e, "AXMenuItemCmdGlyph") as? Int) ?? 0
  let special = [0x02: "Tab", 0x04: "Enter", 0x0B: "Return", 0x17: "Delete", 0x0A: "FwdDelete", 0x1B: "Esc", 0x62: "PgUp", 0x6B: "PgDn", 0x64: "Left", 0x65: "Right", 0x68: "Up", 0x6A: "Down", 0x66: "Home", 0x69: "End",
    0x6F: "F1", 0x70: "F2", 0x71: "F3", 0x72: "F4", 0x73: "F5", 0x74: "F6", 0x75: "F7", 0x76: "F8", 0x77: "F9", 0x78: "F10", 0x79: "F11", 0x7A: "F12"]
  let name = special[glyph] ?? key
  if name.isEmpty { return "" }
  let m = (get(e, "AXMenuItemCmdModifiers") as? Int) ?? 0
  return "  [" + (m & 4 != 0 ? "ctrl+" : "") + (m & 2 != 0 ? "opt+" : "") + (m & 1 != 0 ? "shift+" : "") + (m & 8 == 0 ? "cmd+" : "") + name + "]"
}
func menu(_ e: AXUIElement, _ depth: Int) {
  for item in kids(e) {
    if role(item) == "AXMenu" { menu(item, depth); continue }
    let name = label(item)
    if name.isEmpty { continue }
    let on = (get(item, kAXEnabledAttribute) as? Bool) ?? true
    print(String(repeating: "  ", count: depth) + (on ? "" : "- ") + name + shortcut(item) + (text(item, "AXMenuItemMarkChar").isEmpty ? "" : "  (on)"))
    // Names of the person's own files and apps are not the agent's business.
    if !["Open Recent", "Services"].contains(name) { menu(item, depth + 1) }
  }
}
func menus(_ only: String?) {
  guard let bar = element(get(root, kAXMenuBarAttribute)) else { fail("no menu bar") }
  for item in kids(bar) where label(item) != "Apple" && (only == nil || label(item) == only) { print("# \(label(item))"); menu(item, 1) }
}
var budget = 6000
func tree(_ e: AXUIElement, _ origin: CGPoint, _ depth: Int, _ limit: Int, _ filter: String?) {
  if depth > limit || budget <= 0 { return }
  budget -= 1
  let name = label(e), value = String(text(e, kAXValueAttribute).prefix(80))
  if !(name.isEmpty && value.isEmpty) || depth == 0, filter == nil || "\(name) \(value)".localizedCaseInsensitiveContains(filter!) {
    let f = frame(e) ?? .zero
    let on = (get(e, kAXEnabledAttribute) as? Bool) ?? true
    print("\(String(repeating: " ", count: filter == nil ? depth : 0))\(role(e).dropFirst(2)) \"\(name)\"\(value.isEmpty ? "" : " = \(value)") @\(Int(f.minX - origin.x)),\(Int(f.minY - origin.y)) \(Int(f.width))x\(Int(f.height))\(on ? "" : " disabled")")
  }
  for k in kids(e) { tree(k, origin, depth + 1, limit, filter) }
}
func showTree(_ depth: String?, _ filter: String?) {
  let w = guardedWindow(); budget = 6000
  tree(w, frame(w)?.origin ?? .zero, 0, depth.flatMap(Int.init) ?? 12, filter)
  if budget <= 0 { print("... stopped after 6000 controls; use a filter or a smaller depth") }
}

// MARK: Acting without the mouse

func find(_ e: AXUIElement, _ name: String, _ depth: Int = 0, _ out: inout [AXUIElement]) {
  if depth > 30 { return }
  if role(e) != "AXMenuBar", [kAXTitleAttribute, kAXDescriptionAttribute].contains(where: { text(e, $0) == name }) { out.append(e) }
  for k in kids(e) where role(k) != "AXMenuBar" { find(k, name, depth + 1, &out) }
}
func press(_ name: String, _ nth: Int = 1) {
  _ = guardedWindow()
  var found: [AXUIElement] = []; find(root, name, 0, &found)
  let usable = found.filter { e in var n: CFArray?; AXUIElementCopyActionNames(e, &n); return !((n as? [String]) ?? []).isEmpty }
  guard usable.count >= nth else { fail("no control labelled \"\(name)\" (\(found.count) found, none to press)") }
  let e = usable[nth - 1]
  var names: CFArray?; AXUIElementCopyActionNames(e, &names)
  let actions = names as? [String] ?? []
  let action = actions.contains(kAXPressAction) ? kAXPressAction : actions[0]
  let r = AXUIElementPerformAction(e, action as CFString)
  // A control that opens a menu or a dialog often answers late.
  print(r == .success || r == .cannotComplete ? "pressed \(role(e)) \"\(name)\"\(usable.count > 1 ? " (\(nth) of \(usable.count))" : "")" : "press failed: \(r.rawValue)")
}
func pick(_ path: String) {
  _ = guardedWindow()
  guard var at = element(get(root, kAXMenuBarAttribute)) else { fail("no menu bar") }
  for part in path.components(separatedBy: " > ") {
    let items = kids(at).flatMap { role($0) == "AXMenu" ? kids($0) : [$0] }
    guard let next = items.first(where: { label($0) == part }) else { fail("no menu item \"\(part)\"") }
    at = next
  }
  if (get(at, kAXEnabledAttribute) as? Bool) == false { fail("\"\(path)\" is disabled now") }
  AXUIElementPerformAction(at, kAXPressAction as CFString); print("picked \(path)")
}
func shot(_ file: String) {
  _ = guardedWindow()
  let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? []
  let mine = list.filter { ($0[kCGWindowOwnerPID as String] as? pid_t) == pid && ($0[kCGWindowAlpha as String] as? Double ?? 1) > 0 }
    .filter { let b = $0[kCGWindowBounds as String] as? [String: Double] ?? [:]; return (b["Width"] ?? 0) > 30 && (b["Height"] ?? 0) > 20 }
  let origin = mainWindow.flatMap(frame)?.origin ?? .zero
  let base = (file as NSString).deletingPathExtension
  // The biggest document window first, then menus and dialogs.
  let sorted = mine.sorted { area($0) > area($1) }.prefix(6)
  if sorted.isEmpty { fail("no window of \(args[1]) is on the screen") }
  for (i, w) in sorted.enumerated() {
    let out = i == 0 ? "\(base).png" : "\(base)-\(i + 1).png"
    let b = w[kCGWindowBounds as String] as! [String: Double]
    sh("/usr/sbin/screencapture", ["-x", "-o", "-l\(w[kCGWindowNumber as String] as! Int)", out])
    sh("/usr/bin/sips", ["--resampleWidth", "\(Int(b["Width"]!))", out])
    print("\(out) \(Int(b["Width"]!))x\(Int(b["Height"]!)) at \(Int(b["X"]! - origin.x)),\(Int(b["Y"]! - origin.y)) in the main window")
  }
}
func area(_ w: [String: Any]) -> Double { let b = w[kCGWindowBounds as String] as? [String: Double] ?? [:]; return (b["Width"] ?? 0) * (b["Height"] ?? 0) }
func sh(_ path: String, _ a: [String]) {
  let p = Process(); p.executableURL = URL(fileURLWithPath: path); p.arguments = a
  p.standardOutput = FileHandle.nullDevice; p.standardError = FileHandle.nullDevice
  try? p.run(); p.waitUntilExit()
}

// MARK: Mouse and keyboard

let source = CGEventSource(stateID: .hidSystemState)
let markFile = NSHomeDirectory() + "/.cache/desk/last-input"
func now() -> Double { ProcessInfo.processInfo.systemUptime }
func lastEvent() -> Double {
  let kinds: [CGEventType] = [.keyDown, .leftMouseDown, .rightMouseDown, .mouseMoved, .leftMouseDragged, .scrollWheel, .flagsChanged]
  return now() - (kinds.map { CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: $0) }.min() ?? 0)
}
var mark = Double((try? String(contentsOfFile: markFile, encoding: .utf8)) ?? "") ?? 0
func post(_ e: CGEvent?, _ pause: Double = 0.03) {
  e?.post(tap: .cghidEventTap); usleep(UInt32(pause * 1_000_000)); mark = now()
}
func personIsHere() -> Bool { lastEvent() > mark + 0.25 }
func waitForPerson() {
  let start = now()
  while personIsHere() && now() - lastEvent() < 60 {
    if now() - start > 1200 { fail("the person has been busy for 20 minutes; use the commands that do not take the mouse") }
    sleep(1)
  }
  mark = now()
}
var previous: NSRunningApplication?, mouse = CGPoint.zero
func finish() {
  try? "\(mark)".write(toFile: markFile, atomically: true, encoding: .utf8)
}
func ready() {
  if personIsHere() { finish(); fail("the person came back, so the rest of the steps were not done; run them again later") }
  let w = guardedWindow()
  if NSWorkspace.shared.frontmostApplication?.processIdentifier != pid {
    AXUIElementSetAttributeValue(root, kAXFrontmostAttribute as CFString, kCFBooleanTrue)
    AXUIElementPerformAction(w, kAXRaiseAction as CFString)
    usleep(500_000)
    guard element(get(root, kAXMainWindowAttribute)) != nil, (get(root, kAXFrontmostAttribute) as? Bool) == true else { finish(); fail("could not bring \(args[1]) to the front") }
  }
}
let keys: [String: CGKeyCode] = ["return": 36, "enter": 76, "tab": 48, "space": 49, "delete": 51, "backspace": 51, "fwddelete": 117, "esc": 53, "escape": 53,
  "left": 123, "right": 124, "down": 125, "up": 126, "home": 115, "end": 119, "pgup": 116, "pgdn": 121,
  "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111,
  "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17,
  "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35,
  "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "`": 50]
func flags(_ names: [String]) -> CGEventFlags {
  names.reduce(into: CGEventFlags()) { f, n in
    switch n { case "cmd": f.insert(.maskCommand); case "shift": f.insert(.maskShift); case "opt", "alt": f.insert(.maskAlternate); case "ctrl": f.insert(.maskControl); case "fn": f.insert(.maskSecondaryFn); default: fail("unknown key \(n)") }
  }
}
func key(_ combo: String) {
  var parts = combo.lowercased().split(separator: "+").map(String.init)
  guard let last = parts.popLast(), let code = keys[last] else { fail("unknown key \(combo)") }
  let f = flags(parts)
  for down in [true, false] { let e = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: down); e?.flags = f; post(e, 0.05) }
}
func type(_ s: String) {
  for ch in s {
    let u = Array(String(ch).utf16)
    for down in [true, false] { let e = CGEvent(keyboardEventSource: source, virtualKey: 0, keyDown: down); e?.flags = []; e?.keyboardSetUnicodeString(stringLength: u.count, unicodeString: u); post(e, 0.012) }
  }
}
func mouseEvent(_ t: CGEventType, _ p: CGPoint, _ b: CGMouseButton, _ n: Int64, _ f: CGEventFlags) {
  let e = CGEvent(mouseEventSource: source, mouseType: t, mouseCursorPosition: p, mouseButton: b)
  e?.setIntegerValueField(.mouseEventClickState, value: n); e?.flags = f; post(e, 0.04)
}
func openMenus() -> [AXUIElement] {
  var out: [AXUIElement] = []
  func walk(_ e: AXUIElement, _ d: Int) { if d > 25 { return }; for k in kids(e) { let r = role(k); if r == "AXMenuBar" { continue }; if r == "AXMenu" { out.append(k) } else { walk(k, d + 1) } } }
  if let f = element(get(root, kAXFocusedUIElementAttribute)) { walk(f, 15) }
  if out.isEmpty { walk(root, 0) }
  return out
}
func number(_ s: String) -> Double { guard let n = Double(s) else { fail("not a number: \(s)") }; return n }

func step(_ line: String, _ held: CGEventFlags = []) {
  let words = line.split(separator: " ", maxSplits: 1).map(String.init)
  let rest = words.count > 1 ? words[1] : "", a = rest.split(separator: " ").map(String.init)
  func at(_ i: Int) -> CGPoint {
    guard a.count > i + 1, let o = frame(guardedWindow())?.origin else { fail("\(line): needs a position") }
    return CGPoint(x: o.x + number(a[i]), y: o.y + number(a[i + 1]))
  }
  switch words[0] {
  case "with": let w = rest.split(separator: " ", maxSplits: 1).map(String.init); if w.count < 2 { fail(line) }; step(w[1], flags(w[0].split(separator: "+").map(String.init)))
  case "click", "double", "triple", "right":
    ready(); let p = at(0), right = words[0] == "right", n = ["double": 2, "triple": 3][words[0]] ?? 1
    mouseEvent(.mouseMoved, p, .left, 0, held)
    for i in 1...n { mouseEvent(right ? .rightMouseDown : .leftMouseDown, p, right ? .right : .left, Int64(i), held); mouseEvent(right ? .rightMouseUp : .leftMouseUp, p, right ? .right : .left, Int64(i), held) }
    usleep(250_000)
  case "move": ready(); mouseEvent(.mouseMoved, at(0), .left, 0, held); usleep(400_000)
  case "drag":
    ready(); let p = at(0), q = at(2)
    mouseEvent(.mouseMoved, p, .left, 0, held); mouseEvent(.leftMouseDown, p, .left, 1, held)
    for i in 1...15 { let t = Double(i) / 15; mouseEvent(.leftMouseDragged, CGPoint(x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t), .left, 1, held) }
    usleep(150_000); mouseEvent(.leftMouseUp, q, .left, 1, held); usleep(250_000)
  case "scroll": ready(); mouseEvent(.mouseMoved, at(0), .left, 0, held); if a.count < 3 { fail(line) }
    let e = CGEvent(scrollWheelEvent2Source: source, units: .line, wheelCount: 1, wheel1: Int32(number(a[2])), wheel2: 0, wheel3: 0); e?.flags = held; post(e, 0.3)
  case "key": ready(); key(rest); usleep(150_000)
  case "type": ready(); type(rest); usleep(150_000)
  case "wait": usleep(UInt32(min(number(rest), 20) * 1_000_000))
  case "menu": let m = openMenus(); if m.isEmpty { print("(no open menu readable; take a shot)") }; m.forEach { menu($0, 0) }
  case "shot": shot(rest)
  case "press": press(rest)
  case "tree": showTree(a.first, a.count > 1 ? a.dropFirst().joined(separator: " ") : nil)
  default: fail("unknown step: \(line)")
  }
}

switch args[0] {
case "windows": windows()
case "menus": menus(args.count > 2 ? args[2] : nil)
case "tree": showTree(args.count > 2 ? args[2] : nil, args.count > 3 ? args[3] : nil)
case "press": guard args.count > 2 else { fail("press needs a label") }; press(args[2], args.count > 3 ? Int(args[3]) ?? 1 : 1)
case "pick": guard args.count > 2 else { fail("pick needs a menu path") }; pick(args[2])
case "shot": guard args.count > 2 else { fail("shot needs a file") }; shot(args[2])
case "run":
  var lines: [String] = []; while let l = readLine() { if !l.trimmingCharacters(in: .whitespaces).isEmpty { lines.append(l) } }
  let lock = open(NSHomeDirectory() + "/.cache/desk/lock", O_CREAT | O_RDWR, 0o600)
  flock(lock, LOCK_EX) // One agent at a time has the mouse. Released when this ends.
  mark = Double((try? String(contentsOfFile: markFile, encoding: .utf8)) ?? "") ?? 0
  _ = guardedWindow(); waitForPerson()
  previous = NSWorkspace.shared.frontmostApplication; mouse = CGEvent(source: nil)?.location ?? .zero
  for l in lines { print("> \(l)"); step(l) }
  if let previous, previous.processIdentifier != pid, !personIsHere() {
    AXUIElementSetAttributeValue(AXUIElementCreateApplication(previous.processIdentifier), kAXFrontmostAttribute as CFString, kCFBooleanTrue)
    CGWarpMouseCursorPosition(mouse); mark = now()
  }
  finish()
default: fail("unknown command \(args[0]); try desk help")
}
