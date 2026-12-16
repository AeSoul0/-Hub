/**
 * @file frontend/src/components/control-plane/skills/hubText.ts
 * @description The texts of the skill and plugin browser on the SKILL page
 * (ADR-110), in English and Italian.
 */
import { catalog } from "@/lib/i18n";

export const HUB_TEXT = catalog("skillsText.HUB_TEXT", {
    en: {
        title: "Browse skills and plugins",
        help: "Marketplaces of Claude Code plugins and repositories of SKILL.md files on GitHub. Only the skills' text is installed, off: commands, agents, hooks, MCP servers and scripts of a plugin are left out, and nothing runs.",
        source: "Source",
        addSource: "Add a GitHub repository",
        addSourcePlaceholder: "owner/name",
        add: "Add",
        sourceInvalid: "Write a GitHub repository as owner/name.",
        sourceAdded: (repo: string) => `${repo} added to the sources.`,
        search: "Search plugins",
        plugins: (shown: number, total: number) =>
            shown === total ? `${total} plugins` : `${shown} of ${total} plugins`,
        collection: "A repository of skills without a marketplace: its skills as one collection.",
        none: "No plugin matches.",
        notOnGitHub: "not on GitHub",
        installedCount: (count: number) => `${count} installed`,
        listedSkills: (count: number) => (count === 1 ? "1 skill" : `${count} skills`),
        details: (name: string) => `Details of ${name}`,
        unavailable: "The source cannot be read",
        loading: "Reading the source…",
        readingPlugin: "Reading the plugin's skills…",
        from: (origin: string) => `From ${origin}`,
        skillsTitle: "Skills it brings",
        noSkills: "This plugin brings no skill ÆHub can install.",
        installedSkill: "installed",
        cannotImport: "cannot be imported",
        chars: (count: number) => `${count.toLocaleString("en-US")} characters`,
        leftOutTitle: "Left out: ÆHub never runs a plugin's code",
        commands: (count: number) => `${count} commands`,
        agents: (count: number) => `${count} agents`,
        hooks: "hooks (code run on events)",
        mcpServers: "MCP servers (connect them from TOOLS → Connections)",
        bundled: (count: number) => `${count} files bundled with the skills (scripts, references)`,
        nothingLeftOut: "Nothing: the plugin is only skills.",
        truncated: "GitHub cut the list of files: some skills may be missing.",
        install: "Install",
        reinstall: "Install again",
        uninstall: "Uninstall",
        uninstallTitle: (name: string) => `Uninstall ${name}?`,
        uninstallBody: (count: number) =>
            `${count === 1 ? "Its skill is" : `Its ${count} skills are`} removed from SKILLS. You can install it again later.`,
        uninstalled: (names: string[]) =>
            names.length
                ? `Removed: ${names.join(", ")}.`
                : "No skill of this plugin was installed.",
        dialogTitle: (name: string) => `Install ${name}`,
        what: (count: number, repo: string) =>
            `${count === 1 ? "1 skill" : `${count} skills`} from ${repo}, installed off: read each before turning it on.`,
        progress: (done: number, total: number, bytes: number) =>
            `${done} of ${total} files · ${(bytes / 1024).toFixed(1)} KB`,
        downloading: "Downloading",
        states: {
            idle: "Not started",
            running: "Downloading and checking…",
            done: "Installed.",
            partial: "Installed in part.",
            failed: "Not installed.",
            cancelled: "Cancelled: nothing was installed.",
        },
        imported: (names: string[]) => `New or changed, off: ${names.join(", ")}`,
        unchanged: (names: string[]) => `Already there, unchanged: ${names.join(", ")}`,
        failedTitle: "Not installed",
        cancel: "Cancel",
        retry: "Retry",
        close: "Close",
    },
    it: {
        title: "Sfoglia skill e plugin",
        help: "Marketplace di plugin di Claude Code e repository di file SKILL.md su GitHub. Si installa solo il testo delle skill, spente: comandi, agenti, hook, server MCP e script di un plugin restano fuori, e niente viene eseguito.",
        source: "Fonte",
        addSource: "Aggiungi un repository GitHub",
        addSourcePlaceholder: "proprietario/nome",
        add: "Aggiungi",
        sourceInvalid: "Scrivi un repository GitHub come proprietario/nome.",
        sourceAdded: (repo: string) => `${repo} aggiunto alle fonti.`,
        search: "Cerca plugin",
        plugins: (shown: number, total: number) =>
            shown === total ? `${total} plugin` : `${shown} di ${total} plugin`,
        collection:
            "Un repository di skill senza marketplace: le sue skill come un'unica raccolta.",
        none: "Nessun plugin corrisponde.",
        notOnGitHub: "non su GitHub",
        installedCount: (count: number) => `${count} installate`,
        listedSkills: (count: number) => (count === 1 ? "1 skill" : `${count} skill`),
        details: (name: string) => `Dettagli di ${name}`,
        unavailable: "Non riesco a leggere la fonte",
        loading: "Leggo la fonte…",
        readingPlugin: "Leggo le skill del plugin…",
        from: (origin: string) => `Da ${origin}`,
        skillsTitle: "Skill che porta",
        noSkills: "Questo plugin non porta skill che ÆHub possa installare.",
        installedSkill: "installata",
        cannotImport: "non importabile",
        chars: (count: number) => `${count.toLocaleString("it-IT")} caratteri`,
        leftOutTitle: "Restano fuori: ÆHub non esegue mai il codice di un plugin",
        commands: (count: number) => `${count} comandi`,
        agents: (count: number) => `${count} agenti`,
        hooks: "hook (codice eseguito su eventi)",
        mcpServers: "server MCP (collegali da STRUMENTI → Collegamenti)",
        bundled: (count: number) => `${count} file allegati alle skill (script, riferimenti)`,
        nothingLeftOut: "Niente: il plugin è fatto solo di skill.",
        truncated: "GitHub ha tagliato l'elenco dei file: potrebbero mancare delle skill.",
        install: "Installa",
        reinstall: "Installa di nuovo",
        uninstall: "Disinstalla",
        uninstallTitle: (name: string) => `Disinstallare ${name}?`,
        uninstallBody: (count: number) =>
            `${count === 1 ? "La sua skill viene rimossa" : `Le sue ${count} skill vengono rimosse`} da SKILL. Puoi installarlo di nuovo quando vuoi.`,
        uninstalled: (names: string[]) =>
            names.length
                ? `Rimosse: ${names.join(", ")}.`
                : "Nessuna skill di questo plugin era installata.",
        dialogTitle: (name: string) => `Installa ${name}`,
        what: (count: number, repo: string) =>
            `${count === 1 ? "1 skill" : `${count} skill`} da ${repo}, installate spente: leggile prima di accenderle.`,
        progress: (done: number, total: number, bytes: number) =>
            `${done} di ${total} file · ${(bytes / 1024).toFixed(1).replace(".", ",")} KB`,
        downloading: "Scarico",
        states: {
            idle: "Non avviata",
            running: "Scarico e controllo…",
            done: "Installato.",
            partial: "Installato in parte.",
            failed: "Non installato.",
            cancelled: "Annullato: non è stato installato niente.",
        },
        imported: (names: string[]) => `Nuove o cambiate, spente: ${names.join(", ")}`,
        unchanged: (names: string[]) => `Già presenti, invariate: ${names.join(", ")}`,
        failedTitle: "Non installate",
        cancel: "Annulla",
        retry: "Riprova",
        close: "Chiudi",
    },
});
