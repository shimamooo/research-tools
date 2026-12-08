"""Just enough Xlib (through ctypes) for drag and drop on X11: being the drop target for other
windows (XdndProxy), relaying the protocol to them, and dropping data on a window ourselves.

Everything runs on an X connection of its own, driven from the GLib main loop.
"""

from __future__ import annotations

import ctypes as C

from gi.repository import GLib

Window = Atom = Time = C.c_ulong

# event types and masks (X.h)
DESTROY_NOTIFY, PROPERTY_NOTIFY = 17, 28
SELECTION_CLEAR, SELECTION_REQUEST, SELECTION_NOTIFY, CLIENT_MESSAGE = 29, 30, 31, 33
STRUCTURE_NOTIFY_MASK, PROPERTY_CHANGE_MASK = 1 << 17, 1 << 22
PROP_MODE_REPLACE, PROPERTY_NEW_VALUE = 0, 0
NONE, CURRENT_TIME, ANY_PROPERTY_TYPE = 0, 0, 0
CONTROL_MASK = 1 << 2
BUTTON_MASKS = (1 << 8) | (1 << 9) | (1 << 10)
XDND_VERSION = 5


def _event(*fields):
    return type("Ev", (C.Structure,), {"_fields_": [
        ("type", C.c_int), ("serial", C.c_ulong), ("send_event", C.c_int),
        ("display", C.c_void_p)] + list(fields)})


XClientMessageEvent = _event(("window", Window), ("message_type", Atom), ("format", C.c_int),
                             ("l", C.c_long * 5))
XSelectionRequestEvent = _event(("owner", Window), ("requestor", Window), ("selection", Atom),
                                ("target", Atom), ("property", Atom), ("time", Time))
XSelectionEvent = _event(("requestor", Window), ("selection", Atom), ("target", Atom),
                         ("property", Atom), ("time", Time))
XPropertyEvent = _event(("window", Window), ("atom", Atom), ("time", Time), ("state", C.c_int))
XDestroyWindowEvent = _event(("event", Window), ("window", Window))
XAnyEvent = _event(("window", Window))


class XEvent(C.Union):
    _fields_ = [("type", C.c_int), ("xany", XAnyEvent), ("xclient", XClientMessageEvent),
                ("xselectionrequest", XSelectionRequestEvent), ("xselection", XSelectionEvent),
                ("xproperty", XPropertyEvent), ("xdestroywindow", XDestroyWindowEvent),
                ("pad", C.c_long * 24)]


class XSetWindowAttributes(C.Structure):
    _fields_ = [("background_pixmap", C.c_ulong), ("background_pixel", C.c_ulong),
                ("border_pixmap", C.c_ulong), ("border_pixel", C.c_ulong),
                ("bit_gravity", C.c_int), ("win_gravity", C.c_int), ("backing_store", C.c_int),
                ("backing_planes", C.c_ulong), ("backing_pixel", C.c_ulong),
                ("save_under", C.c_int), ("event_mask", C.c_long),
                ("do_not_propagate_mask", C.c_long), ("override_redirect", C.c_int),
                ("colormap", C.c_ulong), ("cursor", C.c_ulong)]


class XRectangle(C.Structure):
    _fields_ = [("x", C.c_short), ("y", C.c_short), ("width", C.c_ushort),
                ("height", C.c_ushort)]


INPUT_ONLY, CW_EVENT_MASK, CW_OVERRIDE_REDIRECT = 2, 1 << 11, 1 << 9
SHAPE_BOUNDING, SHAPE_INPUT, SHAPE_SET = 0, 2, 0


def _load():
    x = C.CDLL("libX11.so.6")
    d, w, a, t = C.c_void_p, Window, Atom, Time
    pi, pu = C.POINTER(C.c_int), C.POINTER(C.c_uint)
    sigs = {
        "XCreateWindow": (w, [d, w, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_uint, C.c_int,
                              C.c_uint, C.c_void_p, C.c_ulong,
                              C.POINTER(XSetWindowAttributes)]),
        "XMoveResizeWindow": (C.c_int, [d, w, C.c_int, C.c_int, C.c_uint, C.c_uint]),
        "XMapRaised": (C.c_int, [d, w]), "XUnmapWindow": (C.c_int, [d, w]),
        "XTranslateCoordinates": (C.c_int, [d, w, w, C.c_int, C.c_int, pi, pi,
                                            C.POINTER(w)]),
        "XGetGeometry": (C.c_int, [d, w, C.POINTER(w), pi, pi, pu, pu, pu, pu]),
        "XQueryTree": (C.c_int, [d, w, C.POINTER(w), C.POINTER(w),
                                 C.POINTER(C.POINTER(w)), pu]),
        "XOpenDisplay": (d, [C.c_char_p]), "XCloseDisplay": (C.c_int, [d]),
        "XConnectionNumber": (C.c_int, [d]), "XPending": (C.c_int, [d]),
        "XNextEvent": (C.c_int, [d, C.POINTER(XEvent)]),
        "XInternAtom": (a, [d, C.c_char_p, C.c_int]), "XGetAtomName": (C.c_void_p, [d, a]),
        "XFree": (C.c_int, [C.c_void_p]), "XDefaultRootWindow": (w, [d]),
        "XCreateSimpleWindow": (w, [d, w, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_uint,
                                    C.c_ulong, C.c_ulong]),
        "XDestroyWindow": (C.c_int, [d, w]), "XSelectInput": (C.c_int, [d, w, C.c_long]),
        "XChangeProperty": (C.c_int, [d, w, a, a, C.c_int, C.c_int, C.c_void_p, C.c_int]),
        "XDeleteProperty": (C.c_int, [d, w, a]),
        "XGetWindowProperty": (C.c_int, [d, w, a, C.c_long, C.c_long, C.c_int, a,
                                         C.POINTER(a), C.POINTER(C.c_int),
                                         C.POINTER(C.c_ulong), C.POINTER(C.c_ulong),
                                         C.POINTER(C.c_void_p)]),
        "XSendEvent": (C.c_int, [d, w, C.c_int, C.c_long, C.POINTER(XEvent)]),
        "XConvertSelection": (C.c_int, [d, a, a, a, w, t]),
        "XSetSelectionOwner": (C.c_int, [d, a, w, t]), "XGetSelectionOwner": (w, [d, a]),
        "XQueryPointer": (C.c_int, [d, w, C.POINTER(w), C.POINTER(w), C.POINTER(C.c_int),
                                    C.POINTER(C.c_int), C.POINTER(C.c_int), C.POINTER(C.c_int),
                                    C.POINTER(C.c_uint)]),
        "XFlush": (C.c_int, [d]), "XSync": (C.c_int, [d, C.c_int]),
    }
    for name, (res, args) in sigs.items():
        fn = getattr(x, name)
        fn.restype, fn.argtypes = res, args
    try:
        ext = C.CDLL("libXext.so.6")
        ext.XShapeCombineRectangles.restype = None
        ext.XShapeCombineRectangles.argtypes = [d, w, C.c_int, C.c_int, C.c_int,
                                                C.POINTER(XRectangle), C.c_int, C.c_int,
                                                C.c_int]
        x.shape = ext.XShapeCombineRectangles
    except OSError:
        x.shape = None
    return x


_ERROR_HANDLER = C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_void_p)


class Connection:
    """An X connection: atoms, properties, client messages and selections."""

    def __init__(self, name: str | None = None):
        self.x = _load()
        self.dpy = self.x.XOpenDisplay(name.encode() if name else None)
        if not self.dpy:
            raise RuntimeError(f"can't open X display {name or ''}")
        self.root = self.x.XDefaultRootWindow(self.dpy)
        self.errors = 0
        self._handler = _ERROR_HANDLER(self._error)   # keep a reference
        self.x.XSetErrorHandler.restype = C.c_void_p
        self.x.XSetErrorHandler(self._handler)
        self._atoms, self._names = {}, {}
        self.handlers = []          # functions called with every event
        self._requests = {}         # (window, property) -> selection request in progress
        self._owned = {}            # selection atom -> (window, provider)
        GLib.io_add_watch(self.x.XConnectionNumber(self.dpy), GLib.PRIORITY_DEFAULT,
                          GLib.IOCondition.IN, lambda *_: self.drain() or True)
        GLib.timeout_add(100, lambda: self.drain() or True)   # replies can queue events

    def _error(self, _dpy, _event):
        self.errors += 1   # BadWindow and the like: a window went away; never fatal
        return 0

    def checked(self, fn, *args):
        """Run fn and report whether the server raised an error for it."""
        before = self.errors
        result = fn(*args)
        self.x.XSync(self.dpy, 0)
        return result, self.errors == before

    # ------------------------------------------------------------------ atoms
    def atom(self, name: str) -> int:
        if name not in self._atoms:
            value = self.x.XInternAtom(self.dpy, name.encode(), 0)
            self._atoms[name], self._names[value] = value, name
        return self._atoms[name]

    def name(self, atom: int) -> str:
        if not atom:
            return ""
        if atom not in self._names:
            ptr = self.x.XGetAtomName(self.dpy, atom)
            if not ptr:
                return ""
            value = C.string_at(ptr).decode(errors="replace")
            self.x.XFree(ptr)
            self._names[atom], self._atoms[value] = value, atom
        return self._names[atom]

    # ------------------------------------------------------------------ properties
    def get(self, window: int, prop: str | int, delete=False):
        """(type atom, format, value): bytes for format 8, a list of ints for 16/32."""
        prop = self.atom(prop) if isinstance(prop, str) else prop
        typ, fmt = Atom(), C.c_int()
        nitems, after, data = C.c_ulong(), C.c_ulong(), C.c_void_p()
        before = self.errors
        status = self.x.XGetWindowProperty(self.dpy, window, prop, 0, 1 << 24, int(delete),
                                           ANY_PROPERTY_TYPE, C.byref(typ), C.byref(fmt),
                                           C.byref(nitems), C.byref(after), C.byref(data))
        if status != 0 or self.errors != before or not data.value:
            return 0, 0, None
        try:
            n = nitems.value
            if fmt.value == 8:
                value = C.string_at(data.value, n)
            elif fmt.value == 16:
                value = list((C.c_short * n).from_address(data.value))
            else:   # format 32 comes as C longs
                value = [v & 0xFFFFFFFF for v in (C.c_long * n).from_address(data.value)]
            return typ.value, fmt.value, value
        finally:
            self.x.XFree(data)

    def set(self, window: int, prop: str, typ: str, value):
        """Set a property: bytes (format 8) or a list of ints (format 32)."""
        if isinstance(value, (bytes, bytearray)):
            buf, fmt, n = C.create_string_buffer(bytes(value), len(value)), 8, len(value)
        else:
            buf, fmt, n = (C.c_long * len(value))(*value), 32, len(value)
        self.x.XChangeProperty(self.dpy, window, self.atom(prop), self.atom(typ), fmt,
                               PROP_MODE_REPLACE, C.cast(buf, C.c_void_p), n)

    def delete(self, window: int, prop: str):
        self.x.XDeleteProperty(self.dpy, window, self.atom(prop))

    def exists(self, window: int) -> bool:
        before = self.errors
        self.get(window, "WM_CLASS")
        self.x.XSync(self.dpy, 0)
        return self.errors == before

    def window_ids(self, window: int, prop: str) -> list[int]:
        _t, fmt, value = self.get(window, prop)
        return value if fmt == 32 and value else []

    def text(self, window: int, prop: str) -> str:
        _t, fmt, value = self.get(window, prop)
        return value.decode(errors="replace") if fmt == 8 and value else ""

    # ------------------------------------------------------------------ windows and events
    def new_window(self, events=PROPERTY_CHANGE_MASK) -> int:
        w = self.x.XCreateSimpleWindow(self.dpy, self.root, -100, -100, 1, 1, 0, 0, 0)
        self.x.XSelectInput(self.dpy, w, events)
        return w

    def new_input_window(self, events=PROPERTY_CHANGE_MASK) -> int:
        """An invisible window that the window manager leaves alone: mapped, it takes the
        pointer over its area (see cover)."""
        attrs = XSetWindowAttributes(event_mask=events, override_redirect=1)
        return self.x.XCreateWindow(self.dpy, self.root, -100, -100, 1, 1, 0, 0, INPUT_ONLY,
                                    None, CW_EVENT_MASK | CW_OVERRIDE_REDIRECT, C.byref(attrs))

    def cover(self, window: int, rects: list[tuple[int, int, int, int]]):
        """Map an input window over rects (root coordinates), raised above everything."""
        x0, y0 = min(r[0] for r in rects), min(r[1] for r in rects)
        x1, y1 = max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects)
        self.x.XMoveResizeWindow(self.dpy, window, x0, y0, x1 - x0, y1 - y0)
        if self.x.shape:
            arr = (XRectangle * len(rects))(*[XRectangle(x - x0, y - y0, w, h)
                                              for x, y, w, h in rects])
            for kind in (SHAPE_BOUNDING, SHAPE_INPUT):
                self.x.shape(self.dpy, window, kind, 0, 0, arr, len(rects), SHAPE_SET, 0)
        self.x.XMapRaised(self.dpy, window)
        self.flush()

    def uncover(self, window: int):
        self.x.XUnmapWindow(self.dpy, window)
        self.flush()

    def geometry(self, window: int):
        """(x, y, width, height) of a window, x and y on the root; None if it is gone."""
        root, child = Window(), Window()
        x, y = C.c_int(), C.c_int()
        w, h, border, depth = C.c_uint(), C.c_uint(), C.c_uint(), C.c_uint()
        before = self.errors
        ok = self.x.XGetGeometry(self.dpy, window, C.byref(root), C.byref(x), C.byref(y),
                                 C.byref(w), C.byref(h), C.byref(border), C.byref(depth))
        if not ok or self.errors != before:
            return None
        if not self.x.XTranslateCoordinates(self.dpy, window, self.root, 0, 0, C.byref(x),
                                            C.byref(y), C.byref(child)):
            return None
        return x.value, y.value, w.value, h.value

    def top_level(self, window: int) -> int:
        """The child of the root that holds window (its frame, under a reparenting window
        manager)."""
        while True:
            root, parent = Window(), Window()
            children, n = C.POINTER(Window)(), C.c_uint()
            before = self.errors
            ok = self.x.XQueryTree(self.dpy, window, C.byref(root), C.byref(parent),
                                   C.byref(children), C.byref(n))
            if children:
                self.x.XFree(children)
            if not ok or self.errors != before or not parent.value \
                    or parent.value == self.root:
                return window
            window = parent.value

    def destroy(self, window: int):
        self.x.XDestroyWindow(self.dpy, window)

    def watch(self, window: int, events: int):
        self.x.XSelectInput(self.dpy, window, events)

    def send(self, dest: int, message: str, data, window: int | None = None, mask: int = 0):
        """Send a 32-bit client message; its window field is dest unless given."""
        ev = XEvent()
        cm = ev.xclient
        cm.type, cm.display, cm.format = CLIENT_MESSAGE, self.dpy, 32
        cm.window = dest if window is None else window
        cm.message_type = self.atom(message)
        for i, v in enumerate(list(data)[:5]):
            cm.l[i] = int(v)
        self.x.XSendEvent(self.dpy, dest, 0, mask, C.byref(ev))
        self.flush()

    def activate(self, window: int, time: int = CURRENT_TIME):
        """Ask the window manager to bring a window to the front and focus it (as a pager
        would, which window managers honour)."""
        self.send(self.root, "_NET_ACTIVE_WINDOW", [2, time, 0, 0, 0], window=window,
                  mask=(1 << 19) | (1 << 20))   # SubstructureNotify | SubstructureRedirect

    def active_window(self) -> int | None:
        ids = self.window_ids(self.root, "_NET_ACTIVE_WINDOW")
        return ids[0] if ids else None

    def pointer(self):
        """(root x, root y, modifier and button mask)."""
        root, child = Window(), Window()
        rx, ry, wx, wy, mask = C.c_int(), C.c_int(), C.c_int(), C.c_int(), C.c_uint()
        self.x.XQueryPointer(self.dpy, self.root, C.byref(root), C.byref(child), C.byref(rx),
                             C.byref(ry), C.byref(wx), C.byref(wy), C.byref(mask))
        return rx.value, ry.value, mask.value

    def flush(self):
        self.x.XFlush(self.dpy)

    def drain(self):
        ev = XEvent()
        while self.x.XPending(self.dpy):
            self.x.XNextEvent(self.dpy, C.byref(ev))
            self._dispatch(ev)

    def _dispatch(self, ev):
        if ev.type == SELECTION_NOTIFY:
            self._selection_notify(ev.xselection)
        elif ev.type == PROPERTY_NOTIFY:
            self._incr_chunk(ev.xproperty)
        elif ev.type == SELECTION_REQUEST:
            self._selection_request(ev.xselectionrequest)
        elif ev.type == SELECTION_CLEAR:
            self._owned.pop(ev.xselection.selection, None)   # same layout as SelectionClear
        for handler in list(self.handlers):
            try:
                handler(ev)
            except Exception as exc:  # noqa: BLE001 - one bad event must not stop the loop
                import traceback
                traceback.print_exception(exc)

    # ------------------------------------------------------------------ reading a selection
    def convert(self, window: int, selection: str, target: str, time: int, done,
                timeout_ms: int = 4000):
        """Ask for a selection as target; done(bytes or None) runs once it is here."""
        prop = self.atom("ARC_SELECTION_DATA")
        key = (window, prop)
        request = {"done": done, "incr": None}

        def give_up():
            if self._requests.get(key) is request:
                del self._requests[key]
                done(None)
            return False
        request["timer"] = GLib.timeout_add(timeout_ms, give_up)
        self._requests[key] = request
        self.x.XConvertSelection(self.dpy, self.atom(selection), self.atom(target), prop,
                                 window, time)
        self.flush()

    def _finish_request(self, key, value):
        request = self._requests.pop(key, None)
        if request:
            GLib.source_remove(request["timer"])
            request["done"](value)

    def _selection_notify(self, ev):
        key = (ev.requestor, self.atom("ARC_SELECTION_DATA"))
        if key not in self._requests:
            return
        if not ev.property:
            self._finish_request(key, None)
            return
        typ, _fmt, value = self.get(ev.requestor, ev.property, delete=True)
        if typ == self.atom("INCR"):   # it comes in pieces, each a property change
            self._requests[key]["incr"] = bytearray()
            return
        self._finish_request(key, value if isinstance(value, bytes) else None)

    def _incr_chunk(self, ev):
        key = (ev.window, ev.atom)
        request = self._requests.get(key)
        if not request or request["incr"] is None or ev.state != PROPERTY_NEW_VALUE:
            return
        _typ, _fmt, value = self.get(ev.window, ev.atom, delete=True)
        if value:
            request["incr"].extend(value)
        else:
            self._finish_request(key, bytes(request["incr"]))

    # ------------------------------------------------------------------ owning a selection
    def own(self, window: int, selection: str, provider):
        """Own a selection; provider(target name) gives (type name, bytes) or None."""
        sel = self.atom(selection)
        self.x.XSetSelectionOwner(self.dpy, sel, window, CURRENT_TIME)
        self._owned[sel] = (window, provider)
        self.flush()

    def disown(self, selection: str):
        sel = self.atom(selection)
        owned = self._owned.pop(sel, None)
        if owned and self.x.XGetSelectionOwner(self.dpy, sel) == owned[0]:
            self.x.XSetSelectionOwner(self.dpy, sel, NONE, CURRENT_TIME)
            self.flush()

    def _selection_request(self, ev):
        owned = self._owned.get(ev.selection)
        prop = ev.property or ev.target
        target = self.name(ev.target)
        ok = False
        if owned and owned[0] == ev.owner:
            if target == "TARGETS":
                names = ["TARGETS"] + list(owned[1](None) or [])
                self.set(ev.requestor, self.name(prop), "ATOM", [self.atom(n) for n in names])
                ok = True
            else:
                value = owned[1](target)
                if value is not None:
                    typ, data = value
                    self.set(ev.requestor, self.name(prop), typ, data)
                    ok = True
        reply = XEvent()
        sn = reply.xselection
        sn.type, sn.display = SELECTION_NOTIFY, self.dpy
        sn.requestor, sn.selection, sn.target = ev.requestor, ev.selection, ev.target
        sn.property, sn.time = (prop if ok else NONE), ev.time
        self.x.XSendEvent(self.dpy, ev.requestor, 0, 0, C.byref(reply))
        self.flush()
