# Prueba del punto de acceso

Antes de construir lo demás hay que saber si la computadora del docente puede crear la Wi-Fi del aula **sin
internet**, y cuántos teléfonos aguanta. Este programa lo prueba en una computadora real.

## Qué necesita

- La computadora enchufada, sin cable de red.
- Varios teléfonos (cuantos más, mejor). Con los datos móviles **apagados**.
- Python 3.12 o posterior.

## En Linux

```bash
python3 -m pip install --user segno
python3 prueba_red.py
```

Mientras dura la prueba, la computadora se desconecta de la Wi-Fi de su casa. Al terminar (Ctrl+C) la red de prueba
se borra; NetworkManager vuelve a conectarse solo a su Wi-Fi de siempre.

## En Windows

```bash
py -m pip install segno psutil winrt-Windows.Devices.WiFiDirect winrt-Windows.Security.Credentials winrt-Windows.Devices.Enumeration winrt-Windows.Foundation
py prueba_red.py
```

Si Windows pregunta por el firewall, marque **Redes privadas** y toque **Permitir**.

## Qué hacer

1. Corra el programa. Muestra un QR de la Wi-Fi: léalo con la cámara de cada teléfono para conectarse.
2. Luego muestra el QR de la página de prueba: ábrala en cada teléfono y déjela abierta.
3. Si el teléfono dice «Sin internet», toque «Mantener conexión». Anote si algún teléfono no la abre.
4. Deje todo así unos 15 minutos. Si puede, deje un rato sin ningún teléfono conectado, para ver si la red se
   apaga sola.
5. Termine con Ctrl+C. El programa escribe `resultado-prueba-red.txt` (sin nombres de nadie): mándelo al proyecto
   junto con la marca y el modelo de la computadora.
