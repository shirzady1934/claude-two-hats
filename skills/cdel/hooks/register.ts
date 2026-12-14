import type { Register } from 'claude-code'

// The list itself is ~/.local/bin/cdel, which also works outside Claude Code.
const CDEL = ['sh', '-c', 'exec "$HOME/.local/bin/cdel" "$@"', 'cdel']

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'cdel',
      description: 'Delete saved sessions: pick many from a list (undo: /cdel --restore)',
      argumentHint: '[text to filter by | --restore]',
      immediate: true, // opens while Claude is still working, too
    })

    return next(e)
  })

  on('command.run', { command: 'cdel' }, async ($, e) => {
    const args = e.args.trim()

    try {
      // Hands the terminal to the list until it closes; its output comes back empty.
      await $.process.run(args ? [...CDEL, args] : CDEL, { terminal: true })
      const { stdout } = await $.process.run([...CDEL, '--last'])

      return { text: stdout.trim() || 'Nothing changed.', isTextDisplayOnly: true }
    } catch (error) {
      return {
        text: `The list could not open here (${error}). Run cdel in a terminal instead.`,
        isTextDisplayOnly: true,
      }
    }
  })
}
