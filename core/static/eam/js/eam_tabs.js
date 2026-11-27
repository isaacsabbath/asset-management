/* EAM record tabs: turns the fieldsets and inlines of a Django admin change
   form into a vertical tab list (GLPI-style).

   - Each top-level <fieldset class="module"> and each .inline-group is a panel.
   - Count badges: server-provided {title: number} from <script id="eam-tab-counts">,
     plus the saved-row count of inline groups.
   - Tabs containing validation errors are flagged and the first one is opened,
     so a failed save is never hidden behind another tab.
   - The active tab is kept in the URL hash and in sessionStorage, so
     "Save and continue editing" returns to the same tab.
   - Without JavaScript the form simply shows all sections, as normal.

   Plain ES5, no dependencies. Styles: eam/css/custom_admin.css (section 7). */
(function () {
    'use strict';

    var form = document.querySelector('#content-main form');
    if (!form) { return; }

    /* Panels are the direct children of the form's wrapper <div>. */
    var wrapper = null;
    var firstFieldset = form.querySelector('fieldset.module');
    if (firstFieldset) { wrapper = firstFieldset.parentNode; }
    if (!wrapper) { return; }

    var panels = Array.prototype.filter.call(wrapper.children, function (el) {
        return (el.tagName === 'FIELDSET' && el.classList.contains('module')) ||
               el.classList.contains('inline-group');
    });
    if (panels.length < 2) { return; }

    function textOf(el) { return (el && el.textContent || '').replace(/\s+/g, ' ').trim(); }

    function titleOf(panel) {
        var heading = panel.querySelector(':scope > h2, h2.inline-heading, h2');
        return textOf(heading) || 'Details';
    }

    function slugify(text) {
        return text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'tab';
    }

    var serverCounts = {};
    try {
        var countsEl = document.getElementById('eam-tab-counts');
        if (countsEl) { serverCounts = JSON.parse(countsEl.textContent) || {}; }
    } catch (e) { serverCounts = {}; }

    function countFor(panel, title) {
        if (Object.prototype.hasOwnProperty.call(serverCounts, title)) { return serverCounts[title]; }
        var initial = panel.querySelector('input[name$="-INITIAL_FORMS"]');
        if (initial) {
            var n = parseInt(initial.value, 10);
            return isNaN(n) ? null : n;
        }
        return null;
    }

    function hasErrors(panel) {
        return !!panel.querySelector('.errorlist, .errors, .form-row.errors');
    }

    /* ── Build the tab list and move the panels into a panel container ──── */
    var layout = document.createElement('div');
    layout.className = 'eam-tabs';
    var tablist = document.createElement('div');
    tablist.className = 'eam-tablist';
    tablist.setAttribute('role', 'tablist');
    tablist.setAttribute('aria-orientation', 'vertical');
    var panelBox = document.createElement('div');
    panelBox.className = 'eam-tabpanels';
    layout.appendChild(tablist);
    layout.appendChild(panelBox);
    wrapper.insertBefore(layout, panels[0]);

    var tabs = [];
    var usedSlugs = {};

    panels.forEach(function (panel, index) {
        var title = titleOf(panel);
        var slug = slugify(title);
        if (usedSlugs[slug]) { slug += '-' + (index + 1); }
        usedSlugs[slug] = true;

        var tabId = 'eam-tab-' + slug;
        var panelId = 'eam-panel-' + slug;

        var button = document.createElement('button');
        button.type = 'button';
        button.className = 'eam-tab';
        button.id = tabId;
        button.setAttribute('role', 'tab');
        button.setAttribute('aria-controls', panelId);
        button.setAttribute('aria-selected', 'false');
        button.tabIndex = -1;

        var label = document.createElement('span');
        label.textContent = title;
        button.appendChild(label);

        var badge = document.createElement('span');
        var count = countFor(panel, title);
        var errored = hasErrors(panel);
        if (errored) {
            badge.className = 'eam-tab-badge has-errors';
            badge.textContent = '!';
            badge.title = 'This tab has errors';
        } else if (count !== null && count > 0) {
            badge.className = 'eam-tab-badge';
            badge.textContent = String(count);
        }
        if (badge.className) { button.appendChild(badge); }

        panel.id = panel.id || panelId;
        panel.setAttribute('role', 'tabpanel');
        panel.setAttribute('aria-labelledby', tabId);
        panel.hidden = true;

        tablist.appendChild(button);
        panelBox.appendChild(panel);
        tabs.push({ slug: slug, button: button, panel: panel, errored: errored });
    });

    /* ── Selecting a tab ───────────────────────────────────────────────── */
    var storageKey = 'eam.tab:' + window.location.pathname;

    function select(index, focus) {
        tabs.forEach(function (tab, i) {
            var active = i === index;
            tab.button.setAttribute('aria-selected', active ? 'true' : 'false');
            tab.button.tabIndex = active ? 0 : -1;
            tab.panel.hidden = !active;
        });
        if (focus) { tabs[index].button.focus(); }
        try { sessionStorage.setItem(storageKey, tabs[index].slug); } catch (e) { /* ignore */ }
        if (window.history && window.history.replaceState) {
            window.history.replaceState(null, '', '#' + tabs[index].slug);
        }
    }

    function indexOfSlug(slug) {
        for (var i = 0; i < tabs.length; i++) { if (tabs[i].slug === slug) { return i; } }
        return -1;
    }

    tabs.forEach(function (tab, i) {
        tab.button.addEventListener('click', function () { select(i, false); });
    });

    tablist.addEventListener('keydown', function (event) {
        var current = -1;
        tabs.forEach(function (tab, i) { if (tab.button === document.activeElement) { current = i; } });
        if (current === -1) { return; }
        var next = null;
        if (event.key === 'ArrowDown' || event.key === 'ArrowRight') { next = (current + 1) % tabs.length; }
        else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') { next = (current - 1 + tabs.length) % tabs.length; }
        else if (event.key === 'Home') { next = 0; }
        else if (event.key === 'End') { next = tabs.length - 1; }
        if (next !== null) { event.preventDefault(); select(next, true); }
    });

    /* ── Initial tab: first with errors > URL hash > remembered > first ─── */
    var initial = 0;
    var firstError = -1;
    tabs.forEach(function (tab, i) { if (tab.errored && firstError === -1) { firstError = i; } });

    if (firstError !== -1) {
        initial = firstError;
    } else {
        var fromHash = indexOfSlug(window.location.hash.replace(/^#/, ''));
        var remembered = -1;
        try { remembered = indexOfSlug(sessionStorage.getItem(storageKey) || ''); } catch (e) { remembered = -1; }
        if (fromHash !== -1) { initial = fromHash; }
        else if (remembered !== -1) { initial = remembered; }
    }
    select(initial, false);

    /* Jet and Django scripts may reveal a field in a hidden tab (e.g. a
       validation message from the browser); open the tab that holds it. */
    form.addEventListener('invalid', function (event) {
        for (var i = 0; i < tabs.length; i++) {
            if (tabs[i].panel.contains(event.target)) { select(i, false); break; }
        }
    }, true);
})();
