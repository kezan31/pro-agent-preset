#!/usr/bin/env node
// Static checks for cordis.patch.yml after rebasing Pro onto the installed
// DSH standard preset template. Run: npm run verify (or: node scripts/verify-preset.mjs)
//
// DSH_INSTALL_DIR must point at the running @deepseek-ai/dsh installation.

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const installDir = process.env.DSH_INSTALL_DIR

if (!installDir || !fs.existsSync(path.join(installDir, 'package.json'))) {
  console.error('DSH_INSTALL_DIR is not set to a DSH installation. Run this inside a DSH shell or set it manually.')
  process.exit(2)
}

const yamlEntry = path.join(installDir, 'node_modules', 'yaml', 'dist', 'index.js')
if (!fs.existsSync(yamlEntry)) {
  console.error(`Cannot find the yaml parser shipped with DSH: ${yamlEntry}`)
  process.exit(2)
}
const yaml = await import(pathToFileURL(yamlEntry).href)

const proFile = path.join(ROOT, 'cordis.patch.yml')
const stdFile = path.join(installDir, 'node_modules', '@deepseek-ai', 'dsh-web-app', 'presets', 'standard.patch.yml')
const dshManifest = JSON.parse(fs.readFileSync(path.join(installDir, 'package.json'), 'utf8'))
const webAppManifest = JSON.parse(fs.readFileSync(
  path.join(installDir, 'node_modules', '@deepseek-ai', 'dsh-web-app', 'package.json'), 'utf8'))
const pkg = JSON.parse(fs.readFileSync(path.join(ROOT, 'package.json'), 'utf8'))

let checks = 0
let failures = 0
function check(ok, message) {
  checks++
  if (ok) console.log(`  ok   ${message}`)
  else {
    failures++
    console.error(`  FAIL ${message}`)
  }
}

function load(file) {
  const doc = yaml.parseDocument(fs.readFileSync(file, 'utf8'))
  if (doc.errors.length > 0) throw new Error(`${file}: ${doc.errors.map(String).join('\n')}`)
  return doc.toJS()
}

function declaration(layers, id) {
  return layers.flatMap(layer => layer?.insert ?? []).find(entry => entry.id === id)
}

function walk(plugins, parent = '') {
  const out = []
  for (const p of plugins ?? []) {
    const key = parent === '' ? p.id : `${parent}/${p.id}`
    out.push({ key, p })
    if (Array.isArray(p.config)) out.push(...walk(p.config, key))
  }
  return out
}

function packageRoot(name) {
  const parts = name.split('/')
  return name.startsWith('@') ? parts.slice(0, 2).join('/') : parts[0]
}

console.log(`DSH install: ${installDir}`)
console.log(`runtime manifest: ${dshManifest.name}@${dshManifest.version}`)

console.log('\n[1] installation / manifest')
check(dshManifest.name === '@deepseek-ai/dsh', 'DSH_INSTALL_DIR is an @deepseek-ai/dsh installation')
check(webAppManifest.version === dshManifest.version, `dsh-web-app template version matches DSH (${dshManifest.version})`)
check(pkg.dsh?.bundle?.patch === './cordis.patch.yml', 'package.json points dsh.bundle.patch at ./cordis.patch.yml')
check(typeof pkg.engines?.dsh === 'string', `engines.dsh declared: ${pkg.engines?.dsh}`)

console.log('\n[2] declaration identity')
const pro = declaration(load(proFile), 'preset-pro-agent')
const std = declaration(load(stdFile), 'preset-standard')
check(pro !== undefined, 'cordis.patch.yml declares preset-pro-agent')
check(std !== undefined, 'installed standard.patch.yml declares preset-standard')
if (!pro || !std) process.exit(1)

check(pro.name === '@deepseek-ai/dsh-agent-preset', 'outer name is @deepseek-ai/dsh-agent-preset')
check(pro.config?.id === 'pro-agent', 'config.id is pro-agent')
check(pro.config?.name === 'Pro模式', 'config.name is Pro模式')
check(typeof pro.config?.description === 'string' && pro.config.description.length > 0, 'config.description is set')
check(pro.config?.order === 2, 'config.order is 2 (after standard order 1)')
check(fs.readFileSync(proFile, 'utf8').includes(`@deepseek-ai/dsh ${dshManifest.version}`),
  `file header records the current baseline DSH ${dshManifest.version}`)

const proPlugins = pro.config?.plugins ?? []
const stdPlugins = std.config?.plugins ?? []
const proRows = new Map(walk(proPlugins).map(x => [x.key, x.p]))
const stdRows = new Map(walk(stdPlugins).map(x => [x.key, x.p]))

console.log('\n[3] template parity')
const missing = [...stdRows.keys()].filter(key => !proRows.has(key))
const extra = [...proRows.keys()].filter(key => !stdRows.has(key))
check(missing.length === 0, `all standard rows are present${missing.length ? `; missing: ${missing.join(', ')}` : ''}`)
check(extra.length === 0, `no rows outside the standard template${extra.length ? `; extra: ${extra.join(', ')}` : ''}`)
check(proPlugins.length === stdPlugins.length, `same top-level plugin count as standard (${stdPlugins.length})`)

console.log('\n[4] plugin packages resolve in this DSH installation')
const unresolved = []
for (const { key, p } of walk(proPlugins)) {
  if (p.name === 'cordis:group') continue
  if (typeof p.name !== 'string') {
    unresolved.push(`${key}: name is not a string`)
    continue
  }
  const manifest = path.join(installDir, 'node_modules', packageRoot(p.name), 'package.json')
  if (!fs.existsSync(manifest)) unresolved.push(`${key}: ${p.name}`)
}
check(unresolved.length === 0, `all ${proRows.size} rows resolve${unresolved.length ? `; unresolved:\n    ${unresolved.join('\n    ')}` : ''}`)
check(!walk(proPlugins).some(({ p }) => p.name === '@deepseek-ai/dsh-tool-office'),
  'retired @deepseek-ai/dsh-tool-office row is gone')

console.log('\n[5] documented Pro customizations')
const row = key => proRows.get(key)
const prefix = row('persona')?.config?.prefix
check(typeof prefix === 'string' && prefix.startsWith('你由 {{model}} 模型驱动。') && prefix.includes('整段代码仅允许出现在写入文件时。'),
  'persona.config.prefix is the custom Pro prompt')
check(row('command-goal')?.disabled === true && row('tool-goal')?.disabled === true, 'command-goal and tool-goal are disabled')
check(row('planning/plan-mode')?.disabled === true, 'plan-mode is disabled')
check(row('compaction/compaction-basic')?.config?.headroomTokens === 8192, 'compaction-basic headroomTokens is 8192')
const skillDirs = row('skill-filesystem')?.config?.customSkillDirs
check(Array.isArray(skillDirs) && skillDirs.some(d => typeof d === 'string' && d.includes('@deepseek-ai/dsh-agent-preset/package.json')) && skillDirs.some(d => typeof d === 'string' && d.includes('@local/dsh-pro-agent-preset/package.json')),
  'skill-filesystem keeps the DSH skill dir and appends this repo skills dir')
check(row('delegation/tool-subagent')?.config?.agentOptions === undefined,
  'tool-subagent has no pinned agentOptions fallback route')
check(row('delegation/tool-subagent-fork')?.disabled === true, 'tool-subagent-fork is disabled')
check(row('delegation/tool-workflow')?.disabled === true, 'tool-workflow is disabled')

console.log('\n[6] standard-template surfaces that must arrive through the copy')
check(row('delegation/tool-subagent-control')?.config?.interrupt === false, 'tool-subagent-control has standard interrupt: false')
check(row('tool-document')?.name === '@deepseek-ai/dsh-tool-document', 'tool-document uses @deepseek-ai/dsh-tool-document')
check(row('tool-cordis')?.name === '@deepseek-ai/dsh-tool-cordis', 'tool-cordis is present for cordis_inspect')
check(row('tool-fs')?.config?.applyPatch === undefined, 'tool-fs leaves applyPatch to the standard default')

console.log('\n[7] repo-local skills')

const skillsDir = path.join(ROOT, 'skills')
const expectedSkills = ['arch', 'arch-guard', 'exec', 'pm-maint', 'perf-bottleneck']
const actualSkills = fs.readdirSync(skillsDir, { withFileTypes: true }).filter(e => e.isDirectory()).map(e => e.name).sort()
check(JSON.stringify(actualSkills) === JSON.stringify([...expectedSkills].sort()),
  `skills/ contains the expected skill directories (${expectedSkills.join(', ')})`)

const badSkills = []
const missingResources = []
for (const name of expectedSkills) {
  const file = path.join(skillsDir, name, 'SKILL.md')
  if (!fs.existsSync(file)) {
    badSkills.push(`${name}: missing SKILL.md`)
    continue
  }
  const text = fs.readFileSync(file, 'utf8')
  const fm = text.match(/^---\r?\n([\s\S]*?)\r?\n---/)
  if (!fm) {
    badSkills.push(`${name}: no frontmatter`)
    continue
  }
  const meta = yaml.parse(fm[1]) || {}
  if (meta.name !== name) badSkills.push(`${name}: frontmatter name is ${JSON.stringify(meta.name)}`)
  if (typeof meta.description !== 'string' || meta.description.trim() === '') badSkills.push(`${name}: missing description`)
  for (const match of text.matchAll(/scripts\/([A-Za-z0-9_.-]+\.(?:py|ps1))/g)) {
    const resource = path.join(skillsDir, name, 'scripts', match[1])
    if (!fs.existsSync(resource)) missingResources.push(`${name}: scripts/${match[1]}`)
  }
}
check(badSkills.length === 0, 'every repo-local SKILL.md has frontmatter with matching name and description' + (badSkills.length ? `; ${badSkills.join('; ')}` : ''))
check(missingResources.length === 0, 'every scripts/ resource referenced by SKILL.md exists' + (missingResources.length ? `; missing: ${missingResources.join(', ')}` : ''))
check(!fs.existsSync(path.join(skillsDir, 'arch', 'scripts', '__pycache__')), 'no generated __pycache__ was copied into skills/')

console.log(`\n${failures === 0 ? 'PASS' : 'FAIL'}: ${checks - failures}/${checks} checks passed.`)
process.exit(failures === 0 ? 0 : 1)
