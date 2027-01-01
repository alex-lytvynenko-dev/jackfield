// The Mac app: a window for the dashboard, a symbol in the menu bar, and the control center running behind them.
// The control center itself is the Python program in the folder center, which is inside the app. Built by mac/build.sh.
import Cocoa
import ServiceManagement
import WebKit

let address = URL(string: "http://localhost:8790/")!
let ukrainian = Locale.preferredLanguages.first?.hasPrefix("uk") ?? false
func say(_ english: String, _ ukrainianText: String) -> String { ukrainian ? ukrainianText : english }

/// Runs the control center and ends it with the app.
final class ControlCenter {
    private var process: Process?
    private var errors = Data()
    private var started = Date.distantPast
    private var failures = 0
    var failed: ((String) -> Void)?

    /// Python from the app itself, from python.org or Homebrew, or Apple's. The one in /usr/bin only when the Command Line Tools
    /// are there, because it would ask to install them otherwise.
    static func python() -> String? {
        let files = FileManager.default
        var found = [Bundle.main.resourcePath! + "/python/bin/python3", "/Library/Frameworks/Python.framework/Versions/Current/bin/python3",
                     "/opt/homebrew/bin/python3", "/usr/local/bin/python3"]
        if files.fileExists(atPath: "/Library/Developer/CommandLineTools/usr/bin/python3") || files.fileExists(atPath: "/Applications/Xcode.app/Contents/Developer/usr/bin/python3") {
            found.append("/usr/bin/python3")
        }
        return found.first { file in
            guard files.isExecutableFile(atPath: file) else { return false }
            let test = Process()
            test.executableURL = URL(fileURLWithPath: file)
            test.arguments = ["-I", "-c", "import sys; sys.exit(sys.version_info < (3, 9))"]
            test.standardError = FileHandle.nullDevice
            guard (try? test.run()) != nil else { return false }
            test.waitUntilExit()
            return test.terminationStatus == 0
        }
    }

    var running: Bool { process?.isRunning ?? false }

    func start() {
        guard !running else { return }
        guard let python = Self.python() else {
            failed?(say("Jackfield needs Python 3.9 or later. Install it from python.org, then press Try again.",
                        "Для Jackfield потрібен Python 3.9 або новіший. Установіть його з python.org і натисніть «Спробувати ще раз»."))
            return
        }
        let new = Process(), problems = Pipe()
        new.executableURL = URL(fileURLWithPath: python)
        new.arguments = ["-m", "jackfield", "--no-browser", "--until-closed"]
        new.currentDirectoryURL = Bundle.main.resourceURL!.appendingPathComponent("center")
        var environment = ProcessInfo.processInfo.environment
        // Programs that Finder starts get a short PATH, without the places where Claude Code and Tailscale often are.
        environment["PATH"] = "\(NSHomeDirectory())/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        environment["PYTHONDONTWRITEBYTECODE"] = "1"        // nothing may be added to a signed app
        environment["JACKFIELD_APP"] = "1"
        new.environment = environment
        new.standardInput = Pipe()      // closes when the app ends, however that happens, and the control center ends as well
        new.standardOutput = FileHandle.nullDevice
        new.standardError = problems
        errors = Data()
        problems.fileHandleForReading.readabilityHandler = { handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil }
            DispatchQueue.main.async { self.errors = (self.errors + data).suffix(4000) }
        }
        new.terminationHandler = { ended in
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { self.ended(ended) }
        }
        started = Date()
        do { try new.run(); process = new } catch { failed?(error.localizedDescription) }
    }

    private func ended(_ old: Process) {
        guard old === process else { return }
        process = nil
        failures = Date().timeIntervalSince(started) > 60 ? 1 : failures + 1
        if failures < 3 { start() } else { failed?(String(decoding: errors, as: UTF8.self)) }
    }

    func tryAgain() { failures = 0; start() }

    func stop() {
        guard let old = process, old.isRunning else { return }
        process = nil
        (old.standardInput as? Pipe)?.fileHandleForWriting.closeFile()
        // It gives the Ethernet port back first. That takes a moment, but must not keep the Mac from shutting down.
        let limit = Date().addingTimeInterval(8)
        while old.isRunning && Date() < limit { RunLoop.current.run(until: Date().addingTimeInterval(0.05)) }
        if old.isRunning { old.terminate() }
    }
}

final class App: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate, WKScriptMessageHandlerWithReply {
    private let center = ControlCenter()
    private var window: NSWindow!
    private var web: WKWebView!
    private var symbol: NSStatusItem!
    private var loginItem: NSMenuItem!
    private var loaded = false, waiting = false

    func applicationDidFinishLaunching(_ note: Notification) {
        let event = NSAppleEventManager.shared().currentAppleEvent
        let atLogin = event?.eventID == kAEOpenApplication && event?.paramDescriptor(forKeyword: keyAEPropData)?.enumCodeValue == keyAELaunchedAsLogInItem
        makeMenus()
        makeWindow()
        center.failed = { [weak self] text in self?.show(problem: text) }
        if atLogin {
            NSApp.setActivationPolicy(.accessory)
        } else {
            open(nil)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self.open(nil) }      // with Stage Manager the first one can leave the window at the side
        }
        connect()
        Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in self?.connect() }
    }

    // MARK: the control center

    /// Uses a Jackfield that runs already, for example one that was started in Terminal. Otherwise starts the one in the app.
    private func connect() {
        guard !waiting else { return }
        waiting = true
        var request = URLRequest(url: address.appendingPathComponent("api/state"), cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 4)
        request.httpShouldHandleCookies = false
        URLSession.shared.dataTask(with: request) { data, response, _ in
            let there = (response as? HTTPURLResponse)?.statusCode == 200 && data.map { String(decoding: $0, as: UTF8.self).contains("\"networks\"") } ?? false
            DispatchQueue.main.async {
                self.waiting = false
                if there {
                    if !self.loaded { self.loaded = true; self.web.load(URLRequest(url: address)) }
                } else if !self.center.running && !self.stopped {
                    self.center.start()
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.7) { self.connect() }
                } else if self.center.running && !self.loaded {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { self.connect() }
                }
            }
        }.resume()
    }

    private var stopped = false
    private func show(problem: String) {
        stopped = true
        loaded = false
        let alert = NSAlert()
        alert.messageText = say("Jackfield could not start", "Не вдалося запустити Jackfield")
        alert.informativeText = problem
        alert.addButton(withTitle: say("Try again", "Спробувати ще раз"))
        alert.addButton(withTitle: say("Quit", "Завершити"))
        NSApp.activate(ignoringOtherApps: true)
        if alert.runModal() == .alertFirstButtonReturn { stopped = false; center.tryAgain(); connect() } else { NSApp.terminate(nil) }
    }

    func applicationWillTerminate(_ note: Notification) { center.stop() }

    // MARK: window and menus

    private func makeWindow() {
        let settings = WKWebViewConfiguration()
        settings.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "jackfield")
        web = WKWebView(frame: .zero, configuration: settings)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsMagnification = false
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 820), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "Jackfield"
        window.contentView = web
        window.minSize = NSSize(width: 380, height: 480)
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()
        window.setFrameAutosaveName("dashboard")
    }

    @objc func open(_ sender: Any?) {
        NSApp.setActivationPolicy(.regular)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    /// Closing the window leaves Jackfield running in the menu bar, for plug-ins and for paired phones.
    func windowWillClose(_ note: Notification) { NSApp.setActivationPolicy(.accessory) }
    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { false }
    func applicationShouldHandleReopen(_ app: NSApplication, hasVisibleWindows: Bool) -> Bool { open(nil); return true }

    private func makeMenus() {
        let bar = NSMenu()
        func menu(_ title: String, _ items: [NSMenuItem]) {
            let item = NSMenuItem(), menu = NSMenu(title: title)
            items.forEach(menu.addItem)
            item.submenu = menu
            bar.addItem(item)
        }
        func item(_ title: String, _ action: Selector?, _ key: String = "", _ flags: NSEvent.ModifierFlags = .command, target: AnyObject? = nil) -> NSMenuItem {
            let new = NSMenuItem(title: title, action: action, keyEquivalent: key)
            new.keyEquivalentModifierMask = flags
            new.target = target
            return new
        }
        let quit = say("Quit Jackfield", "Завершити Jackfield")
        menu("Jackfield", [item(say("About Jackfield", "Про Jackfield"), #selector(NSApplication.orderFrontStandardAboutPanel(_:))), .separator(),
                           item(say("Hide Jackfield", "Сховати Jackfield"), #selector(NSApplication.hide(_:)), "h"), .separator(),
                           item(quit, #selector(NSApplication.terminate(_:)), "q")])
        // Without this menu, the shortcuts for copying and pasting do nothing in the page.
        menu(say("Edit", "Редагувати"), [item(say("Undo", "Скасувати"), Selector(("undo:")), "z"), item(say("Redo", "Повторити"), Selector(("redo:")), "z", [.command, .shift]), .separator(),
                                         item(say("Cut", "Вирізати"), #selector(NSText.cut(_:)), "x"), item(say("Copy", "Копіювати"), #selector(NSText.copy(_:)), "c"),
                                         item(say("Paste", "Вставити"), #selector(NSText.paste(_:)), "v"), item(say("Select All", "Вибрати все"), #selector(NSText.selectAll(_:)), "a")])
        menu(say("View", "Вигляд"), [item(say("Reload", "Оновити"), #selector(reload(_:)), "r", target: self), item(say("Larger", "Більше"), #selector(larger(_:)), "+", target: self),
                                     item(say("Smaller", "Менше"), #selector(smaller(_:)), "-", target: self), item(say("Actual Size", "Звичайний розмір"), #selector(usual(_:)), "0", target: self)])
        menu(say("Window", "Вікно"), [item(say("Close", "Закрити"), #selector(NSWindow.performClose(_:)), "w"), item(say("Minimize", "Згорнути"), #selector(NSWindow.performMiniaturize(_:)), "m")])
        NSApp.mainMenu = bar

        symbol = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        symbol.button?.image = NSImage(systemSymbolName: "cable.connector", accessibilityDescription: "Jackfield") ?? NSImage(systemSymbolName: "network", accessibilityDescription: "Jackfield")
        loginItem = item(say("Open at Login", "Відкривати під час входу"), #selector(switchLogin(_:)), target: self)
        let small = NSMenu()
        [item(say("Open Jackfield", "Відкрити Jackfield"), #selector(open(_:)), target: self), loginItem, .separator(), item(quit, #selector(NSApplication.terminate(_:)))].forEach(small.addItem)
        symbol.menu = small
        loginItem.state = atLogin ? .on : .off
    }

    @objc private func reload(_ sender: Any?) { web.load(URLRequest(url: address)) }
    @objc private func larger(_ sender: Any?) { web.pageZoom = min(2, web.pageZoom + 0.1) }
    @objc private func smaller(_ sender: Any?) { web.pageZoom = max(0.6, web.pageZoom - 0.1) }
    @objc private func usual(_ sender: Any?) { web.pageZoom = 1 }

    // MARK: start at login

    private var atLogin: Bool { SMAppService.mainApp.status == .enabled }

    private func setLogin(_ on: Bool) -> String? {
        do {
            if on { try SMAppService.mainApp.register() } else { try SMAppService.mainApp.unregister() }
        } catch { return error.localizedDescription }
        loginItem.state = atLogin ? .on : .off
        if on && SMAppService.mainApp.status == .requiresApproval { SMAppService.openSystemSettingsLoginItems() }
        return nil
    }

    @objc private func switchLogin(_ sender: Any?) {
        guard let problem = setLogin(!atLogin) else { return }
        let alert = NSAlert()
        alert.messageText = problem
        alert.runModal()
    }

    /// Setup in the page asks for the state with {} and changes it with {login: true}.
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage, replyHandler: @escaping (Any?, String?) -> Void) {
        guard message.frameInfo.isMainFrame, message.frameInfo.securityOrigin.host == "localhost" else { return replyHandler(nil, "forbidden") }
        if let on = (message.body as? [String: Any])?["login"] as? Bool, let problem = setLogin(on) { return replyHandler(nil, problem) }
        replyHandler(["login": atLogin], nil)
    }

    // MARK: what a browser would do for the page

    func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if action.shouldPerformDownload { return decisionHandler(.download) }
        guard let url = action.request.url, url.scheme != "about", url.scheme != "blob", !(url.host == "localhost" && url.port == 8790) else { return decisionHandler(.allow) }
        if ["http", "https"].contains(url.scheme ?? "") { NSWorkspace.shared.open(url) }
        decisionHandler(.cancel)
    }

    func webView(_ view: WKWebView, createWebViewWith settings: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url, ["http", "https"].contains(url.scheme ?? "") { NSWorkspace.shared.open(url) }
        return nil
    }

    func webView(_ view: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { loaded = false }
    func webViewWebContentProcessDidTerminate(_ view: WKWebView) { loaded = false }

    func webView(_ view: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = suggestedFilename
        panel.beginSheetModal(for: window) { answer in
            guard answer == .OK, let url = panel.url else { return completionHandler(nil) }
            try? FileManager.default.removeItem(at: url)        // the panel has asked whether to replace it
            completionHandler(url)
        }
    }

    func webView(_ view: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.beginSheetModal(for: window) { answer in completionHandler(answer == .OK ? panel.urls : nil) }
    }

    func webView(_ view: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: say("OK", "Гаразд"))
        alert.addButton(withTitle: say("Cancel", "Скасувати"))
        alert.beginSheetModal(for: window) { answer in completionHandler(answer == .alertFirstButtonReturn) }
    }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
