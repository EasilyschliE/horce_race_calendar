"""A small event bridge for the server-rendered rotation diagram.

No graph engine, animation loop, polling, or remote assets are used.
HTML comes exclusively from presentation.render_rotation, which escapes data.
"""
import streamlit as st

rotation_chart = st.components.v2.component(
    'jra_rotation_chart',
    html='<div class="rotation-chart-host"></div>',
    isolate_styles=False,
    js="""
    export default function({data, parentElement, setTriggerValue}) {
        const root = parentElement.querySelector('.rotation-chart-host');
        const previousScroll = root.querySelector('.rotation-scroll')?.scrollLeft;
        root.innerHTML = data.html;
        const scroller = root.querySelector('.rotation-scroll');
        if (scroller && previousScroll !== undefined) scroller.scrollLeft = previousScroll;
        const click = (event) => {
            const button = event.target.closest('button[data-branch]');
            if (!button || !root.contains(button)) return;
            setTriggerValue('pick', {
                branch: Number(button.dataset.branch),
                index: Number(button.dataset.index)
            });
            document.querySelector('.st-key-race_editor')?.scrollIntoView({block: 'start'});
        };
        root.addEventListener('click', click);
        return () => root.removeEventListener('click', click);
    }
    """,
)
