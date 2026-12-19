// Label crops by painting on them, in ImageJ 1 (tested with 1.46r). No plugin needed.
//
// Install:  Plugins > Macros > Install...  and choose this file.
// Start:    Plugins > Macros > Start labelling  (or press s), then choose the folder of crops.
// Keys:     1 in-grain (red)   2 hairline (green)   3 open (blue)   w width 1, 2, 3
//           u undo the last stroke   r start this crop again   p previous   n next (saves)
//           q save and finish
// Paint with the "Crack pencil" tool: it is chosen for you; if not, pick it from the ">>" at
// the right end of the toolbar. Hold the left button down to paint, let go to end a stroke.
//
// For each crop-NNNN.png in the folder the label is saved beside it as crop-NNNN-label.png: the
// crop itself in colour with the cracks painted over in pure red, green or blue. Every visit is
// appended to labelling-log.csv in the same folder (crop, time opened, time saved).
//
// Everything that changes the picture or writes a file is in the functions below. The keys and the
// pencil only call them, and so does the batch entry at the top (a plan file, see runPlan), so a
// batch run exercises the code the keys use.

var CLASS = newArray("in-grain", "hairline", "open");
var COLOUR = newArray("red", "green", "blue");
var dir = "";             // the folder of crops, with a closing separator
var crops = newArray(0);  // names of the crops, in name order
var at = -1;              // index of the crop on screen, -1 before the start
var colour = 0;           // 0 in-grain red, 1 hairline green, 2 open blue
var width = 2;            // 1, 2 or 3 pixels
var openedAt = "";        // when the crop on screen was opened
var shownID = 0;          // image id of the crop on screen
var lastX = 0;
var lastY = 0;
var quiet = false;        // true in a batch run: no dialogs, messages go to the log

if (getArgument() != "") {
    runPlan(getArgument());
    exit();
}

// ---------------------------------------------------------------- session

function note(text) {
    if (quiet) print("note: " + text);
    else showMessage(text);
}

// True while a crop of this session is on screen (and not closed by hand).
function sessionOn() {
    if (at < 0 || at >= crops.length) return false;
    for (i = 1; i <= nImages; i++) {
        selectImage(i);
        if (getImageID() == shownID) return true;
    }
    return false;
}

// An error the labeller can act on. In a batch run nothing is shown: the text goes to the output.
function fail(text) {
    if (quiet) {
        print("error: " + text);
        exit();
    }
    exit(text);
}

function needSession() {
    if (!sessionOn()) fail("No crop is open. Choose Plugins > Macros > Start labelling: it continues at the first crop with no label.");
}

function stamp() {
    getDateAndTime(year, month, dayOfWeek, dayOfMonth, hour, minute, second, msec);
    return "" + year + "-" + IJ.pad(month + 1, 2) + "-" + IJ.pad(dayOfMonth, 2) + " "
        + IJ.pad(hour, 2) + ":" + IJ.pad(minute, 2) + ":" + IJ.pad(second, 2);
}

function labelName(name) {
    return substring(name, 0, lengthOf(name) - 4) + "-label.png";
}

function listCrops(folder) {
    all = getFileList(folder);
    found = newArray(all.length);
    n = 0;
    for (i = 0; i < all.length; i++) {
        if (matches(all[i], "crop-[0-9]+\\.png")) {
            found[n] = all[i];
            n++;
        }
    }
    found = Array.trim(found, n);
    Array.sort(found);
    return found;
}

function startFolder(folder) {
    if (!endsWith(folder, "/") && !endsWith(folder, "\\")) folder = folder + File.separator;
    list = listCrops(folder);
    if (list.length == 0) fail("There are no crops in that folder. Choose the folder that holds crop-0001.png.");
    dir = folder;
    crops = list;
    // Continue where work stopped: the first crop with no label yet, else the first crop.
    first = 0;
    for (i = crops.length - 1; i >= 0; i--) {
        if (!File.exists(dir + labelName(crops[i]))) first = i;
    }
    showCrop(first, true);
}

function title() {
    return "crop " + (at + 1) + " of " + crops.length + " | painting " + CLASS[colour] + " ("
        + COLOUR[colour] + "), width " + width
        + " | keys: 1 in-grain, 2 hairline, 3 open, w width, u undo, r start again, p back, n next";
}

function showTitle() {
    selectImage(shownID);
    rename(title());
}

// Open crop i. If it has a label, the label is shown so work can go on; otherwise the crop itself
// is shown in colour. `fresh` is false when the same visit goes on (start again).
function showCrop(i, fresh) {
    at = i;
    open(dir + crops[i]);
    cropID = getImageID();
    w = getWidth();
    h = getHeight();
    path = dir + labelName(crops[i]);
    useLabel = false;
    if (fresh && File.exists(path)) {
        open(path);
        if (bitDepth() == 24 && getWidth() == w && getHeight() == h) {
            useLabel = true;
            labelID = getImageID();
            selectImage(cropID);
            close();
            selectImage(labelID);
        } else {
            close();
            selectImage(cropID);
        }
    }
    if (!useLabel) run("RGB Color");
    shownID = getImageID();
    if (fresh) openedAt = stamp();
    showTitle();
    if (!quiet) placeWindow(w, h);
}

// Enlarge so that the crop fills most of the screen height, and move it to the top left.
function placeWindow(w, h) {
    zoom = floor(100 * minOf(0.8 * screenHeight / h, 0.7 * screenWidth / w));
    if (zoom < 100) zoom = 100;
    run("Set... ", "zoom=" + zoom + " x=" + floor(w / 2) + " y=" + floor(h / 2));
    setLocation(10, 10);
}

function saveLabel() {
    selectImage(shownID);
    path = dir + labelName(crops[at]);
    saveAs("PNG", path);
    if (!File.exists(path)) fail("The label could not be saved. Check that the folder can be written to, then press n again.");
    return path;
}

function logVisit() {
    csv = dir + "labelling-log.csv";
    if (!File.exists(csv)) File.append("crop,opened,saved", csv);
    File.append(crops[at] + "," + openedAt + "," + stamp(), csv);
}

function leave() {
    saveLabel();
    logVisit();
    selectImage(shownID);
    close();
}

// Save this crop and go to the next (d = 1) or the previous (d = -1) one.
function step(d) {
    needSession();
    target = at + d;
    if (target < 0) {
        note("This is the first crop.");
        return;
    }
    leave();
    if (target >= crops.length) {
        done = crops.length;
        at = -1;
        note("That was the last crop. All " + done + " labels are saved.");
        return;
    }
    showCrop(target, true);
}

function finish() {
    needSession();
    leave();
    at = -1;
    note("Saved. You can close ImageJ.");
}

// Start the crop on screen again, discarding what is painted on it. The question "are you sure" is
// asked by the key (below), never here, so a batch run never meets a dialog.
function startAgain() {
    needSession();
    selectImage(shownID);
    close();
    showCrop(at, false);
}

// ---------------------------------------------------------------- painting

function setColour(c) {
    colour = c;
    if (sessionOn()) showTitle();
}

function setWidth(w) {
    width = w;
    if (sessionOn()) showTitle();
}

function nextWidth() {
    setWidth(width % 3 + 1);
}

function paintColour() {
    if (colour == 0) setColor(255, 0, 0);
    if (colour == 1) setColor(0, 255, 0);
    if (colour == 2) setColor(0, 0, 255);
}

// A stroke starts: keep a copy of the picture for undo, then paint a dot.
function strokeBegin(x, y) {
    selectImage(shownID);
    snapshot();
    setLineWidth(width);
    paintColour();
    drawLine(x, y, x, y);
    updateDisplay();
    lastX = x;
    lastY = y;
}

// The pencil moved: paint a straight segment from where it was. No smoothing: drawLine does not
// anti-alias.
function strokeMove(x, y) {
    if (x == lastX && y == lastY) return;
    selectImage(shownID);
    setLineWidth(width);
    paintColour();
    drawLine(lastX, lastY, x, y);
    updateDisplay();
    lastX = x;
    lastY = y;
}

// Put back the picture as it was before the last stroke.
function undoStroke() {
    selectImage(shownID);
    reset();
    updateDisplay();
}

// ---------------------------------------------------------------- the keys and the pencil

macro "Start labelling [s]" {
    if (sessionOn()) exit("Labelling has started. Keep going, or press q to save and finish.");
    folder = getDirectory("Choose the folder of crops");
    startFolder(folder);
    setTool("Crack pencil Tool");
}

macro "Crack pencil Tool - C037L1e5aL5a9eD1e" {
    needSession();
    getCursorLoc(x, y, z, flags);
    strokeBegin(x, y);
    while ((flags & 16) != 0) {
        getCursorLoc(x, y, z, flags);
        strokeMove(x, y);
        wait(10);
    }
}

macro "In-grain (red) [1]" { setColour(0); }
macro "Hairline (green) [2]" { setColour(1); }
macro "Open (blue) [3]" { setColour(2); }
macro "Width 1, 2, 3 [w]" { nextWidth(); }
macro "Undo last stroke [u]" {
    needSession();
    undoStroke();
}
macro "Start this crop again [r]" {
    needSession();
    if (getBoolean("Start this crop again? Everything painted on it so far is lost.")) startAgain();
}
macro "Previous crop (saves) [p]" { step(-1); }
macro "Next crop (saves) [n]" { step(1); }
macro "Save and finish [q]" { finish(); }

// ---------------------------------------------------------------- batch entry

// A batch run: ImageJ.exe -batch label-crops.ijm <plan file>. The plan is a text file, one command
// per line, that does what a person does with the keys and the pencil:
//   folder <path>      start on that folder (like Start labelling)
//   colour 1|2|3       key 1, 2 or 3          width        key w
//   down x y           pencil pressed at x, y  move x y    pencil dragged to x, y
//   undo | again | prev | next | finish        keys u, r, p, n, q
//   show               print the window title; pixel x y   print the pixel at x, y
function runPlan(planPath) {
    setBatchMode(true);  // no window opens
    quiet = true;
    lines = split(File.openAsString(planPath), "\n");
    for (k = 0; k < lines.length; k++) {
        line = replace(lines[k], "\r", "");
        if (lengthOf(line) == 0 || startsWith(line, "#")) continue;
        word = split(line, " ");
        cmd = word[0];
        if (cmd == "folder") startFolder(substring(line, 7));
        else if (cmd == "colour") setColour(parseInt(word[1]) - 1);
        else if (cmd == "width") nextWidth();
        else if (cmd == "down") strokeBegin(parseInt(word[1]), parseInt(word[2]));
        else if (cmd == "move") strokeMove(parseInt(word[1]), parseInt(word[2]));
        else if (cmd == "undo") undoStroke();
        else if (cmd == "again") startAgain();
        else if (cmd == "prev") step(-1);
        else if (cmd == "next") step(1);
        else if (cmd == "finish") finish();
        else if (cmd == "show") print("title: " + getTitle());
        else if (cmd == "pixel") {
            v = getPixel(parseInt(word[1]), parseInt(word[2]));
            print("pixel " + word[1] + " " + word[2] + ": " + ((v >> 16) & 255) + " " + ((v >> 8) & 255) + " " + (v & 255));
        } else fail("The plan has a line this macro does not know: " + line);
    }
    print("plan finished");
}
