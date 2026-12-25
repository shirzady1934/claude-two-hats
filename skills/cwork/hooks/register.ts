import type { Register } from 'claude-code'

// The list is ~/.local/bin/cwork, which also works outside Claude Code. The chosen
// chat opens on top of this one; leaving it comes back here.
const run = (...args: string[]) => ['sh', '-c', 'exec "$HOME/.local/bin/cwork" "$@"', 'cwork', ...args]

let renaming = false // one timer per process, also when session.start comes again

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'cwork',
      description: 'Your chats by day: continue in either account, rename, or delete many',
      argumentHint: '[yesterday | any words | --restore]',
      immediate: true, // opens while Claude is still working, too
    })
    await $.command.register({
      name: 'cswitch',
      description: 'Continue this chat in the other account',
    })

    // A copy for the other account gets the name of the chat it was made from. No event tells
    // when Claude Code has made the copy, but the id of the session changes then.
    if (e.isInteractive && !renaming) {
      renaming = true
      let done = ''
      let tries = 0
      let waiting = ''
      $.clock.every(2000, async () => {
        try {
          const id = await $.session.id()
          if (id === done) return
          tries = id === waiting ? tries + 1 : 0
          waiting = id
          const { stdout } = await $.process.run(run('--name-for', id))
          const name = stdout.trim()
          if (name === '?' && tries < 30) return // its name is not written yet: ask for a minute
          done = id
          if (name && name !== '?') await $.command.run({ command: 'rename', args: name })
        } catch {
          // asked again in 2 seconds
        }
      })
    }

    return next(e)
  })

  on('command.run', { command: ['cwork', 'cswitch'] }, async ($, e) => {
    const words = e.args.trim()
    const rest = e.command === 'cswitch' ? ['--switch'] : words ? [words] : []

    try {
      const id = await $.session.id()
      await $.process.run(run('--inside', id, ...rest), { terminal: true })
      const { stdout } = await $.process.run(run('--picked', id))

      const { text, leave } = JSON.parse(stdout)
      // After this command has ended: /exit cannot run while it is still being answered.
      if (leave) $.clock.after(300, () => $.command.run({ command: 'exit' }))

      return { text, isTextDisplayOnly: true }
    } catch (error) {
      return {
        text: `This could not open here (${error}). Run cwork in a terminal instead.`,
        isTextDisplayOnly: true,
      }
    }
  })
}
