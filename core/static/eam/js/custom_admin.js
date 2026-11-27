/* EAM admin shell: sidebar collapse, accordion groups, "Go to" filter,
   mobile drawer and the user menu. Plain ES5, no dependencies.
   Markup: templates/admin/eam/sidebar.html */
(function () {
    'use strict';

    var root = document.documentElement;
    var body = document.body;
    var STORAGE_KEY = 'eam.sidebar';

    function remember(value) {
        try { localStorage.setItem(STORAGE_KEY, value); } catch (e) { /* private mode: ignore */ }
    }

    /* ── Collapse / expand (desktop). The initial state is applied by a tiny
          inline script in <head> so the page does not flash. ─────────────── */
    var collapseBtn = document.getElementById('eam-collapse');
    function syncCollapseButton() {
        if (!collapseBtn) { return; }
        var collapsed = root.classList.contains('eam-collapsed');
        collapseBtn.setAttribute('aria-pressed', collapsed ? 'true' : 'false');
        collapseBtn.title = collapsed ? 'Expand menu' : 'Collapse menu';
    }
    if (collapseBtn) {
        collapseBtn.addEventListener('click', function () {
            var collapsed = root.classList.toggle('eam-collapsed');
            remember(collapsed ? 'collapsed' : 'expanded');
            syncCollapseButton();
        });
    }
    syncCollapseButton();

    /* ── Accordion: one group open at a time ───────────────────────────── */
    var groups = Array.prototype.slice.call(document.querySelectorAll('.eam-group'));

    function setOpen(group, open) {
        group.classList.toggle('is-open', open);
        var toggle = group.querySelector('.eam-group-toggle');
        if (toggle) { toggle.setAttribute('aria-expanded', open ? 'true' : 'false'); }
    }

    groups.forEach(function (group) {
        var toggle = group.querySelector('.eam-group-toggle');
        if (!toggle) { return; }
        toggle.addEventListener('click', function () {
            var willOpen = !group.classList.contains('is-open');
            groups.forEach(function (other) { if (other !== group) { setOpen(other, false); } });
            setOpen(group, willOpen);
        });
    });

    /* ── "Go to..." filter: narrows the menu; Enter opens the first match ── */
    var filterInput = document.getElementById('eam-goto');
    if (filterInput) {
        var initiallyOpen = groups.map(function (g) { return g.classList.contains('is-open'); });

        var applyFilter = function () {
            var term = filterInput.value.trim().toLowerCase();
            groups.forEach(function (group, index) {
                var items = Array.prototype.slice.call(group.querySelectorAll('.eam-sub li'));
                var groupLabel = (group.querySelector('.eam-group-toggle') || {}).textContent || '';
                var groupMatches = term && groupLabel.toLowerCase().indexOf(term) !== -1;
                var anyVisible = false;
                items.forEach(function (li) {
                    var match = !term || groupMatches || li.textContent.toLowerCase().indexOf(term) !== -1;
                    li.hidden = !match;
                    if (match) { anyVisible = true; }
                });
                group.hidden = !!term && !anyVisible;
                setOpen(group, term ? anyVisible : initiallyOpen[index]);
            });
        };

        filterInput.addEventListener('input', applyFilter);
        filterInput.addEventListener('keydown', function (event) {
            if (event.key === 'Enter') {
                var first = document.querySelector('.eam-group:not([hidden]) .eam-sub li:not([hidden]) a');
                if (first) { window.location.href = first.href; }
                event.preventDefault();
            } else if (event.key === 'Escape') {
                filterInput.value = '';
                applyFilter();
            }
        });
    }

    /* ── Mobile drawer ──────────────────────────────────────────────────── */
    var menuBtn = document.getElementById('eam-menu-btn');
    var backdrop = document.getElementById('eam-backdrop');

    function setDrawer(open) {
        body.classList.toggle('eam-nav-open', open);
        if (backdrop) { backdrop.hidden = !open; }
        if (menuBtn) { menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false'); }
    }
    if (menuBtn) {
        menuBtn.addEventListener('click', function () {
            setDrawer(!body.classList.contains('eam-nav-open'));
        });
    }
    if (backdrop) { backdrop.addEventListener('click', function () { setDrawer(false); }); }

    /* ── User menu (<details>): close on outside click / Escape ─────────── */
    var userMenu = document.querySelector('details.eam-user');
    document.addEventListener('click', function (event) {
        if (userMenu && userMenu.open && !userMenu.contains(event.target)) { userMenu.open = false; }
    });
    document.addEventListener('keydown', function (event) {
        if (event.key !== 'Escape') { return; }
        setDrawer(false);
        if (userMenu) { userMenu.open = false; }
    });
})();
