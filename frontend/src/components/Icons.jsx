/**
 * Purpose-built minimal SVG icon set matched to IBM Plex 1.75px stroke weight.
 * Every icon defaults to aria-hidden="true" so paired labels carry semantics.
 */

const base = {
    width: 16,
    height: 16,
    viewBox: '0 0 16 16',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.5,
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
    'aria-hidden': true,
};

export function IconIncidents(props) {
    return (
        <svg {...base} {...props}>
            <rect x="2" y="2.5" width="12" height="11" rx="1.5" />
            <path d="M5 6h6M5 9h4M5 11.5h2.5" />
        </svg>
    );
}

export function IconIntegrations(props) {
    return (
        <svg {...base} {...props}>
            <circle cx="3.5" cy="4" r="1.5" />
            <circle cx="12.5" cy="8" r="1.5" />
            <circle cx="3.5" cy="12" r="1.5" />
            <path d="M5 4h2.5a1.5 1.5 0 0 1 1.5 1.5V6.5a1.5 1.5 0 0 0 1.5 1.5H11M5 12h2.5a1.5 1.5 0 0 0 1.5-1.5V9.5A1.5 1.5 0 0 1 10.5 8" />
        </svg>
    );
}

export function IconKey(props) {
    return (
        <svg {...base} {...props}>
            <circle cx="5.5" cy="8" r="2.75" />
            <path d="M8.25 8H14M12 8v2.2M14 8v1.6" />
        </svg>
    );
}

export function IconSearch(props) {
    return (
        <svg {...base} {...props}>
            <circle cx="7" cy="7" r="4.25" />
            <path d="M10.2 10.2 13.5 13.5" />
        </svg>
    );
}

export function IconPlus(props) {
    return (
        <svg {...base} {...props}>
            <path d="M8 3v10M3 8h10" />
        </svg>
    );
}

export function IconRefresh(props) {
    return (
        <svg {...base} {...props}>
            <path d="M13 8a5 5 0 1 1-1.35-3.42" />
            <path d="M13 3v2.5h-2.5" />
        </svg>
    );
}

export function IconBack(props) {
    return (
        <svg {...base} {...props}>
            <path d="M10 3.5 5.5 8 10 12.5" />
        </svg>
    );
}

export function IconLog(props) {
    return (
        <svg {...base} {...props}>
            <path d="M3 4h10M3 8h7M3 12h8.5" />
        </svg>
    );
}

export function IconCommit(props) {
    return (
        <svg {...base} {...props}>
            <circle cx="8" cy="8" r="2.2" />
            <path d="M2 8h3.8M10.2 8H14" />
        </svg>
    );
}

export function IconAlert(props) {
    return (
        <svg {...base} {...props}>
            <path d="M8 2.2 14 13H2L8 2.2Z" />
            <path d="M8 6.5v3M8 11.2v.1" />
        </svg>
    );
}

export function IconPlay(props) {
    return (
        <svg {...base} {...props}>
            <path d="M4.5 3 12.5 8l-8 5V3Z" />
        </svg>
    );
}

export function IconCheck(props) {
    return (
        <svg {...base} {...props}>
            <path d="M3 8.2 6.4 11.5 13 4.5" />
        </svg>
    );
}

export function IconX(props) {
    return (
        <svg {...base} {...props}>
            <path d="M4 4l8 8M12 4l-8 8" />
        </svg>
    );
}

export function IconCopy(props) {
    return (
        <svg {...base} {...props}>
            <rect x="5.5" y="5.5" width="7.5" height="7.5" rx="1" />
            <path d="M10.5 5.5V3.8A.8.8 0 0 0 9.7 3H3.8a.8.8 0 0 0-.8.8v5.9a.8.8 0 0 0 .8.8h1.7" />
        </svg>
    );
}

export function IconDownload(props) {
    return (
        <svg {...base} {...props}>
            <path d="M8 2.5v7.8M4.8 7.5 8 10.7l3.2-3.2M3 13.2h10" />
        </svg>
    );
}

export function IconTrash(props) {
    return (
        <svg {...base} {...props}>
            <path d="M3 4.5h10M6 4.5V3h4v1.5M4.5 4.5l.6 8.2a1 1 0 0 0 1 .9h3.8a1 1 0 0 0 1-.9l.6-8.2" />
        </svg>
    );
}

export function IconUpload(props) {
    return (
        <svg {...base} {...props}>
            <path d="M8 10.5V2.8M4.8 5.8 8 2.6l3.2 3.2M3 13.2h10" />
        </svg>
    );
}

export function IconLink(props) {
    return (
        <svg {...base} {...props}>
            <path d="M6.8 9.2a2.5 2.5 0 0 0 3.54 0l1.9-1.9a2.5 2.5 0 0 0-3.54-3.54L7.7 4.75" />
            <path d="M9.2 6.8a2.5 2.5 0 0 0-3.54 0l-1.9 1.9a2.5 2.5 0 0 0 3.54 3.54l1-.98" />
        </svg>
    );
}

export function IconExternal(props) {
    return (
        <svg {...base} {...props}>
            <path d="M9.5 3H13v3.5M13 3 7.5 8.5M11.8 9.5V12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5.2a1 1 0 0 1 1-1h2.5" />
        </svg>
    );
}

export function IconChevron(props) {
    return (
        <svg {...base} {...props}>
            <path d="M4.5 6.2 8 9.8l3.5-3.6" />
        </svg>
    );
}

export function IconMenu(props) {
    return (
        <svg {...base} {...props}>
            <path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11" />
        </svg>
    );
}

export function IconCpu(props) {
    return (
        <svg {...base} {...props}>
            <rect x="4.5" y="4.5" width="7" height="7" rx="1" />
            <path d="M6.5 2v2.5M9.5 2v2.5M6.5 11.5V14M9.5 11.5V14M2 6.5h2.5M2 9.5h2.5M11.5 6.5H14M11.5 9.5H14" />
        </svg>
    );
}

export function IconTimeline(props) {
    return (
        <svg {...base} {...props}>
            <path d="M3 4h10M3 8h10M3 12h10" />
            <circle cx="6" cy="4" r="1.2" fill="currentColor" stroke="none" />
            <circle cx="10.5" cy="8" r="1.2" fill="currentColor" stroke="none" />
            <circle cx="7.5" cy="12" r="1.2" fill="currentColor" stroke="none" />
        </svg>
    );
}

export function IconTarget(props) {
    return (
        <svg {...base} {...props}>
            <circle cx="8" cy="8" r="5.2" />
            <circle cx="8" cy="8" r="2.1" />
            <circle cx="8" cy="8" r=".5" fill="currentColor" stroke="none" />
        </svg>
    );
}

export function IconBook(props) {
    return (
        <svg {...base} {...props}>
            <path d="M3 3h4.2a1.8 1.8 0 0 1 1.8 1.8V13a1.4 1.4 0 0 0-1.4-1.4H3V3Z" />
            <path d="M13 3H8.8A1.8 1.8 0 0 0 7 4.8V13a1.4 1.4 0 0 1 1.4-1.4H13V3Z" />
        </svg>
    );
}

export function IconSun(props) {
    return (
        <svg {...base} {...props}>
            <circle cx="8" cy="8" r="3" />
            <path d="M8 1.8v1.4M8 12.8v1.4M1.8 8h1.4M12.8 8h1.4M3.6 3.6l1 1M11.4 11.4l1 1M12.4 3.6l-1 1M4.6 11.4l-1 1" />
        </svg>
    );
}

export function IconMoon(props) {
    return (
        <svg {...base} {...props}>
            <path d="M12.8 10.2A5.2 5.2 0 0 1 5.8 3.2a5.4 5.4 0 1 0 7 7Z" />
        </svg>
    );
}

export function IconCommand(props) {
    return (
        <svg {...base} {...props}>
            <path d="M5.2 6.2a1.7 1.7 0 1 1 1.7-1.7v7a1.7 1.7 0 1 1-1.7-1.7h5.6a1.7 1.7 0 1 1-1.7 1.7v-7a1.7 1.7 0 1 1 1.7 1.7H5.2Z" />
        </svg>
    );
}

export function IconArrowRight(props) {
    return (
        <svg {...base} {...props}>
            <path d="M3 8h10M9.2 4.2 13 8l-3.8 3.8" />
        </svg>
    );
}

export function IconDensity(props) {
    return (
        <svg {...base} {...props}>
            <path d="M2.5 4h11M2.5 8h11M2.5 12h11" />
        </svg>
    );
}

export function IconSlack(props) {
    return (
        <svg {...base} {...props}>
            <path d="M5.5 3v10M10.5 3v10M3 6h10M3 10h10" />
        </svg>
    );
}
