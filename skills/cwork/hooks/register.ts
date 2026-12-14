import type { Register } from 'claude-code'

// The list is ~/.local/bin/cwork, which also works outside Claude Code. The chosen
// chat opens on top of this one; leaving it comes back here.
const run = (...args: string[]) => ['sh', '-c', 'exec "$HOME/.local/bin/cwork" "$@"', 'cwork', ...args]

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
    if (e.isInteractive) {
      let seen = ''
      $.clock.every(2000, async () => {
        const id = await $.session.id()
        if (id === seen) return
        seen = id
        const { stdout } = await $.process.run(run('--name-for', id))
        const name = stdout.trim()
        if (name) await $.command.run({ command: 'rename', args: name })
      })
    }

    return next(e)
  })

  on('command.run', { command: ['cwork', 'cswitch'] }, async ($, e) => {
    const words = e.args.trim()
    const rest = e.command === 'cswitch' ? ['--switch'] : words ? [words] : []

    try {
      await $.process.run(run('--inside', await $.session.id(), ...rest), { terminal: true })
      const { stdout } = await $.process.run(run('--picked'))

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
