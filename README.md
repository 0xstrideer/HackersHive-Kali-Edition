# Hackers Hive Theme — Kali Linux

Alterador de tema para o **Kali Linux (XFCE)**: instala o visual **HackersHive** com um comando
e volta ao padrão anterior quando você quiser.

```
[1] Instalar o Hackers Hive
[2] Restaurar Backup
[3] Criar novo backup
[4] Ajuda
[0] Sair
```

## O que o tema altera

- Tema GTK e bordas das janelas **Colloid amarelo** (alternativa: Kali-Dark)
- Ícones **Papirus-Dark** com pastas amarelas
- Papel de parede HackersHive
- Painel preto, relógio e textos do painel em amarelo
- Menu Whisker com bordas amarelas, ícone, avatar e nome **Hackers Hive**
- Terminal (QTerminal) com o esquema **WhiteOnBlack** (fundo preto)
- Prompt `hackers㉿hive` (opcionalmente também no root)

## Uso

```bash
git clone https://github.com/0xstrideer/Kali-Linux-Theme-Customizer.git
cd Kali-Linux-Theme-Customizer
bash Theme-Customizer.sh
```

Execute como usuário normal (sem `sudo`); a senha é pedida apenas para instalar pacotes,
colorir as pastas do Papirus e alterar o nome exibido no menu.

## Backup e restauração

Na primeira instalação, o visual atual é salvo em `~/.local/share/hackers-hive-theme/backup`
(configurações do XFCE, avatar, nome exibido e esquema do terminal). A opção **[2]** restaura
esse estado e remove do `~/.zshrc` e do `gtk.css` apenas os blocos `HACKERS-HIVE` adicionados
pelo tema; o resto dos seus arquivos não é tocado. Instalar de novo não sobrescreve o backup.

A opção **[3] Criar novo backup** substitui o backup existente pelo visual atual do Kali
(útil depois de mudar o visual por conta própria). Se o tema estiver aplicado nesse momento,
o padrão do Kali é salvo para os itens do tema.

Se o sistema já tinha restos de uma instalação anterior (script antigo ou versão anterior deste
projeto), o padrão do Kali é salvo no lugar deles, e esses restos são removidos.

## Dicas

- **Cores do terminal**: o QTerminal regrava suas preferências ao fechar. Depois de instalar ou
  restaurar, feche **todas** as janelas do terminal e abra de novo; o script reaplica o esquema
  automaticamente assim que elas forem fechadas.
- Se algo do painel ou do menu não atualizar, faça logout e login.
- `zsh: corrupt history file` não tem relação com o tema. Para corrigir:
  `mv ~/.zsh_history ~/.zsh_history.bad && strings ~/.zsh_history.bad > ~/.zsh_history && fc -R ~/.zsh_history`

## Estrutura

```
Theme-Customizer.sh            Programa (menu, instalação e restauração)
assets/wallpaper-hackers-hive.png
assets/icon-hackers-hive.jpg   Ícone do menu e avatar
assets/carta.txt               Carta exibida na Ajuda
```

## Créditos

Criado por **0xstrideer** — <https://github.com/0xstrideer>.
Dedicado a Daniel Donda e à comunidade HackersHive.
Tema GTK [Colloid](https://github.com/vinceliuice/Colloid-gtk-theme) e ícones
[Papirus](https://github.com/PapirusDevelopmentTeam/papirus-icon-theme) pertencem aos seus autores.

## Licença

[MIT](LICENSE)
