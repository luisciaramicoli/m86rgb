# M86 RGB

Controle das luzes do teclado **Attack Shark M86** (USB `258a:010c`) no Linux, com janela gráfica e linha de comando.

Não encontrei suporte no Linux para as luzes deste teclado. Rodei o programa oficial em um Windows dentro de uma máquina virtual, capturei a comunicação USB, identifiquei o protocolo e o repliquei em Python.

> Projeto independente, sem ligação com a Attack Shark. Foi testado apenas no meu M86. Outros modelos podem usar o mesmo chip com um protocolo diferente: use por sua conta e risco.

## Recursos

- Efeitos: fixo, respire, rainbow, neon stream e reaction
- Cor livre ou modo multicolorido
- Brilho e velocidade de 0 a 4
- Configuração gravada no próprio teclado
- Botão para restaurar a configuração original

## Requisitos

- Linux com Python 3
- Tkinter para a janela (Fedora: `sudo dnf install python3-tkinter`)

## Instalar

```bash
git clone https://github.com/luisciaramicoli/m86rgb.git
cd m86rgb
./instalar.sh
```

Na primeira vez, a janela oferece o botão **Configurar permissao**, que instala a regra do udev e pede a senha. Para fazer isso pelo terminal:

```bash
sudo cp 70-m86rgb.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
```

## Usar pelo terminal

```bash
./m86rgb.py --status
./m86rgb.py --efeito fixo --cor ff0000
./m86rgb.py --efeito respire --cor 00ff00 --velocidade 2
./m86rgb.py --efeito rainbow --brilho 3
./m86rgb.py --efeito reaction --colorido
./m86rgb.py --restaurar
```

## Protocolo

Relatório de feature `6`, com 520 bytes, na interface 1:

| Início do pacote | Função |
|---|---|
| `06 84` | Pede a configuração atual, lida em seguida com `GET_FEATURE` |
| `06 04` | Grava o efeito (byte 18) e o brilho/velocidade de cada efeito (bytes 64 a 91) |
| `06 0a` | Grava as paletas: 7 cores RGB por efeito |

O programa parte sempre de uma configuração original conhecida e só altera os bytes listados acima. Depois de gravar as cores, ele espera a confirmação do teclado.
