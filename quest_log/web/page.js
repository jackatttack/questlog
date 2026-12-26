/* Quest Log's page script: turns taps into messages for Python.
   Role: present · Part of: quest_log/web
   Takes: the HTML of pages.py and edit_pages.py (data-ql marks taps, with
   data-quest, data-step, data-tab and data-value). Gives: ekSend('ql',
   {do, quest, step, tab, value}). Text fields send themselves
   (editorkit.web.fields); a tap first makes the field in use send its text,
   so nothing typed is lost. A tick shows its check at once and is sent
   after QL_TICK_SEND_MS so the fade plays; Python then redraws. Holds no
   quest rules. Two things happen here because the iPhone keyboard only
   comes up, or stays up, during a tap or a key press: choosing main, side
   or recurring starts the title (qlPickLine), and Return in a new quest's
   title moves on to its steps (qlOnReturn).
   Top-level named functions (no wrapper) so Forge can target each one:
   page.js::qlAct and so on. qlInstall runs once per page. */

var QL_TAP_SLOP = 10;          // finger movement (px) that still counts as a tap
var QL_TICK_SEND_MS = 380;     // how long a tick shows before the redraw

var qlTouchStart = null;

function qlSend(el) {
  window.ekSend('ql', {
    do: el.getAttribute('data-ql'),
    quest: el.getAttribute('data-quest'),
    step: el.getAttribute('data-step'),
    tab: el.getAttribute('data-tab'),
    value: el.getAttribute('data-value')
  });
}

/* Leaving a field makes it send what was typed. */
function qlLeaveField() {
  var field = document.activeElement;
  if (window.ekFields && window.ekFields.isField(field)) { field.blur(); }
}

function qlTick(el) {
  var row = el.closest('.ql-step, .ql-habit');
  if (!row || row.classList.contains('ql-done') || row.classList.contains('ql-habit-done')) { return; }
  row.classList.add(row.classList.contains('ql-habit') ? 'ql-habit-done' : 'ql-done');
  setTimeout(function () { qlSend(el); }, QL_TICK_SEND_MS);
}

/* The first question on a new quest: show the rest and start on the title. */
function qlPickLine(el) {
  document.getElementById('ql-lines').classList.add('ql-picked');
  var title = document.querySelector('.ql-title-field .ek-input');
  if (title) { title.focus(); }
  qlSend(el);
}

function qlAct(el) {
  var what = el.getAttribute('data-ql');
  if (what === 'line' && !document.querySelector('.ql-lines.ql-picked')) { qlPickLine(el); return; }
  if (!el.hasAttribute('data-ql-keep')) { qlLeaveField(); }
  if (what === 'tick' || what === 'finish') { qlTick(el); return; }
  qlSend(el);
}

function qlOnReturn(event) {
  if (event.key !== 'Enter' || !event.target.closest) { return; }
  var holder = event.target.closest('[data-ql-next]');
  if (!holder) { return; }
  event.preventDefault();
  event.stopPropagation();       // fields.js would put the keyboard away
  if (event.target.value.trim()) { window.ekFields.focus(holder.getAttribute('data-ql-next')); }
}

/* The list grew above the field being typed in: bring the field back. */
function qlKeepInView() {
  var field = document.activeElement;
  var holder = field && field.closest ? field.closest('.ql-add') : null;
  if (holder) { holder.scrollIntoView({block: 'nearest'}); }
}

function qlMarked(target) {
  return target && target.closest ? target.closest('[data-ql]') : null;
}

function qlOnTouchStart(event) {
  if (event.touches.length !== 1) { qlTouchStart = null; return; }
  var touch = event.touches[0];
  qlTouchStart = {x: touch.clientX, y: touch.clientY, el: qlMarked(event.target)};
}

function qlOnTouchEnd(event) {
  var began = qlTouchStart;
  qlTouchStart = null;
  if (!began || !began.el) { return; }
  var touch = event.changedTouches[0];
  var moved = Math.abs(touch.clientX - began.x) + Math.abs(touch.clientY - began.y);
  if (moved > QL_TAP_SLOP) { return; }
  event.preventDefault();
  qlAct(began.el);
}

function qlOnClick(event) {
  var el = qlMarked(event.target);
  if (el) { qlAct(el); }
}

function qlInstall() {
  if (window.qlInstalled) { return; }
  window.qlInstalled = true;
  document.addEventListener('touchstart', qlOnTouchStart, {passive: true});
  document.addEventListener('touchend', qlOnTouchEnd, {passive: false});
  document.addEventListener('click', qlOnClick);
  document.addEventListener('keydown', qlOnReturn, true);
}

qlInstall();
