# Análisis de sensibilidad

El **Análisis de Sensibilidad** (o análisis posóptimo) es el procedimiento sistemático mediante el cual se investiga el efecto que produce en la **solución óptima** y en el valor de la **función objetivo** ($Z$) un cambio en uno de los parámetros del modelo, evaluando un cambio a la vez.

## ¿Qué parámetros se evalúan del modelo?

El análisis de sensibilidad examina individualmente dos tipos de parámetros del modelo:

- **Lados derechos (**$b_i$**):** Representan las cantidades disponibles de recursos o los requerimientos mínimos de producción. Su variación pone en riesgo la factibilidad de la solución (que los despejes se mantengan no negativos).
- **Coeficientes de la función objetivo (**$c_j$**):** Representan las ganancias o costos unitarios. Su variación pone en riesgo la **optimalidad** de la solución (que el renglón 0 conserve sus signos adecuados).

## Precio sombra

El precio sombra del recurso $i$ (denotado como $y_i^*$) es la tasa a la que aumenta el valor de la función objetivo ($Z$) cuando se incrementa en una unidad la cantidad disponible de ese recurso ($b_i$).

En caso de una restricción funcional de la forma $≥$ o $=$ su precio sombra se define de nuevo como la tasa a la que puede aumentar $Z$ al incrementar (un poco) el valor de $b_i$.

### Identificar el precio sombra

- **Para restricciones del tipo ≤:** El método simplex identifica este precio sombra como $y_i^* =$ coeficiente de la $i$-ésima variable de holgura (o de exceso) del renglón 0 de la tabla simplex final.
- **Para restricciones del tipo $=$ o $≥$:** Con el método de la gran M, como al iniciar se agregó M a los coeficientes de cada variable artificial en el renglón 0, el valor del precio sombra correspondiente es el **coeficiente actual de esta variable artificial menos M**.
> Excepción — artificial básica en cero: La regla de restar (M) supone que la variable artificial es no básica en el tableau final. Si esta permanece básica con valor (0), su coeficiente en el renglón 0 es (0) por la forma canónica del tableau; por tanto, (0-M) no da el precio sombra. En ese caso, se debe marcar la degeneración y obtener el precio mediante ($y=c_BB^{-1}$) para la base elegida, indicando que podría no ser único. $c_b$ es el vector de coeficientes en la F.O de cada variable que quedó en la base.

### Restricciones activas e inactivas

- **Restricción activa (o de atadura):** es la que se satisface con igualdad estricta en la solución óptima, es decir, su variable de holgura o exceso vale $0$. Las restricciones de igualdad ($=$) siempre son activas.
- **Restricción inactiva:** su holgura o exceso es estrictamente mayor que $0$.
- **Relación con el precio sombra:** toda restricción inactiva tiene precio sombra $y_i^* = 0$ (si sobra recurso, una unidad extra no aumenta $Z$). Una restricción activa normalmente tiene $y_i^* \neq 0$, pero puede tener $y_i^* = 0$ si la solución es degenerada o hay óptimos alternativos. Por eso el precio sombra **no** se usa para decidir si una restricción es activa.

## Costos reducidos

Cuando se aplica el algoritmo Simplex y llega a la solución óptima, habrá productos que **SÍ son fabricados** (variables básicas) y productos que **NO son fabricados** (variables no básicas).

- **Para un producto que NO se fabrica (**$x_j = 0$**):** El **Costo Reducido** es el "monto o castigo" por el cual pierde ese producto. Indica cuánto tendría que aumentar la ganancia de ese producto (o cuánto tendría que bajar su costo de producción) para que valga la pena empezar a fabricarlo.
- **Para un producto que SÍ se fabrica (**$x_j > 0$**):** Como ya es conveniente producirlo, su **costo reducido es** **automáticamente igual a cero (**$0$**). No necesita ninguna ganancia extra para ser atractivo.**

El costo reducido se utiliza en el **Análisis de Sensibilidad** cuando se evalúa el **Rango de Optimalidad** de las ganancias ($c_j$). Permite saber qué tan lejos está un producto “archivado” de volverse rentable sin tener que rehacer todo el ejercicio.

### Obtención del costo reducido en la tabla Simplex Gran M

- El costo reducido de una variable no básica ($x_j$) en el tablero Simplex final se identifica tomando el valor del coeficiente asociado a la columna de la variable en el renglón ($0$).
- Si la variable es básica, se sabe de antemano que su costo reducido es cero.

<aside>
⚠️

Para el cálculo del **Costo Reducido** y el análisis de la rentabilidad de las actividades, **únicamente se tienen en cuenta las variables de decisión reales (**$x_j$**). No se consideran las holguras, exceso o artificiales (ya que estas se emplean para el precio sombra).**

</aside>

**Importante:** *obtener los costos reducidos y precios sombra de un problema de minimización (donde la función original fue multiplicada por $-1$  para llevarla a un problema de maximización equivalente), requiere cambiar el signo de los valores multiplicándolos por -1.*

## Rango de optimalidad ($c_j$)

El **Rango de Optimalidad** (o *intervalo permisible para un coeficiente* $c_j$ *de la función objetivo*) es el intervalo de valores dentro del cual puede subir o bajar la ganancia o coeficiente de costo ($c_j$) de un producto sin que cambie la solución óptima actual del problema.

Mientras el coeficiente $c_j$ se mantenga dentro de su rango de optimalidad, la combinación de productos a fabricar (los valores de las variables de decisión en la solución final) permanece exactamente igual. Lo único que se ajusta automáticamente es el valor total de la ganancia (si la variable modificada es básica).

### Obtención del rango de optimalidad

El cálculo debe separarse en dos casos, dependiendo de si el coeficiente $c_j$ pertenece a un producto que **no fabricamos** (variable no básica) o a uno que **sí fabricamos** (variable básica). el r**ango de optimalidad** mide la variación del precio o costo $c_j$ de las **variables de decisión originales.**

#### Variable NO básica

1. Obtener el costo reducido de la variable.
2. Determina el rango permisible:

$$
-\infty < c_j^{\text{nuevo}} \le c_j^{\text{actual}} + (z_j - c_j) \ \text{(costo reducido)}
$$

#### Variable básica

En la tabla Simplex, cambiar la ganancia de una variable básica **modifica todo el Renglón (0)** de las variables que están fuera de la base. Por eso se debe poner a prueba el Renglón (0) de las columnas no básicas.

1. Ubicar en la columna de **Variables Básicas (VB)** de la tabla final Simplex/Gran M la variable $x_j$ de interés.
2. Identificar el número de renglón $r$  correspondiente a esa variable dentro de la tabla.
3. Registrar el valor actual de su coeficiente en la ecuación de la función objetivo ($c_j^{\text{actual}}$) y define la variación desconocida $\Delta c_j$, de modo que el nuevo coeficiente sea $c_j^{\text{nuevo}} = c_j^{\text{actual}} + \Delta c_j$.
4. Hacer una lista de **todas las variables no básicas** presentes en la solución óptima. Incluye tanto variables de decisión reales no básicas como variables de holgura o exceso no básicas. **No se incluyen las artificiales.**
5. Para cada variable no básica $x_k$, identifica:
    1. Su coeficiente actual en el **Renglón (0).**
    2. El elemento $\bar{a}_{rk}$ situado en la **fila** $r$ (fila de la variable básica $x_j$) y en la **columna de la variable no básica** $x_k$.
6. Al cambiar la ganancia de la variable básica $x_j$ en $\Delta c_j$, el coeficiente de $x_j$ en el renglón 0 deja de ser $0$ y queda en $-\Delta c_j$. Para volver a dejarlo en $0$ se **suma** $\Delta c_j$ veces la fila $r$ al renglón 0.
7. Para cada variable no básica $x_k$, escribe la expresión de su nuevo coeficiente en el renglón 0:
    
    $$
    \text{Nuevo Coeficiente de } x_k = {\text{Coef. Reng (0) actual}} + \Delta c_j \cdot (\bar{a}_{rk})
    $$
    
8. Para garantizar que la solución actual siga siendo óptima en un problema de maximización, exige que el nuevo coeficiente de **cada variable no básica** se mantenga no negativo:
    
    $$
    {\text{Coef. Reng (0) actual}} + \Delta c_j \cdot (\bar{a}_{rk}) \geq 0 \ \text{Para toda variable no básica}
    $$
    
9. Resuelve cada desigualdad para $\Delta c_j$:
    1. **Si** $\bar{a}_{rk} > 0$**:** se obtiene un **límite inferior**: $\Delta c_j \ge -\dfrac{\text{Coef. Reng (0) actual}}{\bar{a}_{rk}}$
    2. **Si** $\bar{a}_{rk} < 0$**:** se obtiene un **límite superior**: $\Delta c_j \le \dfrac{\text{Coef. Reng (0) actual}}{|\bar{a}_{rk}|}$.
    3. **Si** $\bar{a}_{rk} = 0$**:** La desigualdad se cumple para cualquier valor de $\Delta c_j$ (no impone ninguna restricción).
    4. Combina los límites hallados para establecer el intervalo de variación permitido para $\Delta c_j$: $-\Delta c_j^- \le \Delta c_j \le \Delta c_j^+$
    
    5. **Determinar el Rango de Optimalidad Final de** $c_j$: 
    
    $$
    (c_j^{\text{actual}} - \Delta c_j^-) \le c_j^{\text{nuevo}} \le (c_j^{\text{actual}} + \Delta c_j^+)
    $$
    
## Rango de factibilidad (intervalo permisible de los $b_i$)
    
    El **Rango de Factibilidad** (o *intervalo permisible para el lado derecho* $b_i$) es el intervalo continuo de valores en el cual se puede aumentar o reducir la disponibilidad de un recurso (o el requerimiento $b_i$) **sin que se viole la no negatividad de las variables básicas actuales.**
    
    ### Obtención del rango de factibilidad
    
    1. Elige la restricción $i$ cuyo lado derecho $b_i^{\text{actual}}$ deseas analizar.
    2. Expresa el nuevo lado derecho como: $b_i^{\text{nuevo}} = b_i^{\text{actual}} + \Delta b_i$.  Donde $\Delta b_i$ representa el incremento o decremento hipotético.
    3. Ubica en la tabla final de la Gran M la columna correspondiente a la **variable básica inicial de la restricción** $i$ (columna de holgura $S_i$ para restricciones $\le$, o columna artificial $A_i$ para restricciones $\ge$ o $=$).
    4. Copia los números reales de esa columna desde el Renglón (1) hasta el Renglón ($m$). Ese vector columna es $(B^{-1})_{\cdot i}$
    5. Aplica la fórmula de actualización lineal incremental: 
    
    $$
    \mathbf{x_B}^{\text{nuevo}} = \mathbf{x_B}^* + (B^{-1})_{\cdot i} \cdot \Delta b_i
    $$
    
    Donde $\mathbf{x_B}^*$ es el vector columna de los valores actuales del Lado Derecho en la tabla final. Sin incluir al renglón 0.
    
    6. Para que el plan de producción siga siendo realizable, exige que cada variable básica se mantenga no negativa ($\ge 0$): $\mathbf{x_B}^{\text{nuevo}} \geq 0$
        1. Escribe una desigualdad independiente para cada fila $r$ del vector:
        
        $$
        (\text{Valor actual de } x_{B,r}^*) + (\text{Elemento de } (B^{-1})_{\cdot i} \text{ en fila } r) \cdot \Delta b_i \ge 0
        $$
        
    7. Resuelve cada desigualdad para la incógnita $\Delta b_i$:
        1. Si el coeficiente de $\Delta b_i$ es **positivo**, se obtiene un **límite inferior** ($\Delta b_i \ge -\Delta b_i^-$).
        2. Si el coeficiente de $\Delta b_i$ es **negativo**, la desigualdad se invierte y se obtiene un **límite superior** ($\Delta b_i \le \Delta b_i^+$).
        3. Si el coeficiente es **cero**, la desigualdad se cumple siempre y no impone restricciones.
        4. Combina los resultados para obtener el rango permisible de la variación:$-\Delta b_i^- \le \Delta b_i \le \Delta b_i^+$
        5. **Establecer el Rango de Factibilidad Final de** $b_i$: 
        
        $$
        (b_i^{\text{actual}} - \Delta b_i^-) \le b_i^{\text{nuevo}} \le (b_i^{\text{actual}} + \Delta b_i^+)
        $$
        
    8. **Ajustes:**
    - Si en la tabla final queda una variable artificial en la base con valor $0$, su fila se ignora en las desigualdades y se agrega una nota.
    - Si la restricción $i$ se multiplicó por $-1$ al inicio, el rango obtenido es para $b_i' = -b_i$. Si es $[b_i'^{\,\text{mín}},\ b_i'^{\,\text{máx}}]$, el rango en el problema original es $[-b_i'^{\,\text{máx}},\ -b_i'^{\,\text{mín}}]$.
        
        ### **Nota Aclaratoria: Análisis de Sensibilidad en Problemas de Minimización $(\text{Min } Z = -\text{Max } Z')$**
        
        Cuando un problema de minimización se resuelve convirtiéndolo a su equivalente de maximización ($\text{Max } Z' = -Z$), los algoritmos de análisis de sensibilidad se ejecutan sobre la tabla final alcanzada, aplicando los siguientes ajustes según el tipo de intervalo:
        
        #### **Intervalos de Factibilidad (Lados Derechos $b_i$)**
        
        - **Ejecución del Algoritmo:** Se aplica el mismo procedimiento de verificación de no negatividad ($\mathbf{x_B}^{\text{nuevo}} = \mathbf{x_B}^* + (B^{-1})_{\cdot i} \cdot \Delta b_i \ge \mathbf{0}$).
        - **Rango Permisible:** El intervalo de variación $[b_i^{\text{mín}}, b_i^{\text{máx}}]$ en el que la base sigue siendo factible **no sufre ninguna alteración**.
            - Si además la restricción se multiplicó por $-1$ al inicio, aplica el ajuste del punto 8 de la sección anterior.
        - **Ajuste en la Función Objetivo:** Dado que el Renglón (0) de la tabla óptima está expresado en función de ($Z'$), el *precio sombra real ($y_i^*$)* para el problema de minimización se obtiene invirtiendo el signo del valor leído ($y_i^*$):
        $[y_i^* = - y_i']$
        El nuevo costo total dentro del rango permisible se calcula como:
         $Z^{\text{nuevo}} = Z^* + y_i^* \cdot \Delta b_i$.
        
        #### **Intervalos de Optimalidad (Coeficientes $c_j$)**
        
        Dado que en el problema transformado el coeficiente ingresado fue ($c_j' = -c_j$):
        
        - **Variable No Básica ($x_j = 0$, actividad no realizada):**
            - Como la actividad no se ejecuta por ser costosa, un incremento en su costo unitario original ($c_j$) no cambiará la decisión. Por lo tanto, el límite superior siempre es **$+\infty$**.
            - El límite inferior se obtiene restando a $c_j^{\text{actual}}$ el costo reducido leído en el renglón 0 de la tabla de Max $Z'$, $r_j' = z_j' - c_j' \ge 0$:
            
            $$
            c_j^{\text{nuevo}} \ge c_j^{\text{actual}} - r_j'
            $$
            
            (Con el costo reducido ya en términos del problema original, $(z_j - c_j)_{\text{real}} = -r_j'$, la fórmula queda $c_j^{\text{actual}} + (z_j - c_j)_{\text{real}}$.)
            
        - **Variable Básica ($x_j > 0$, actividad realizada):**
            - **Procedimiento:** se aplica la misma regla de los pasos 6 a 9 sobre las columnas no básicas del renglón 0 de la tabla de Max $Z'$:
            
            $$
            \text{Valor actual en Renglón 0} + \Delta c_j' \cdot \bar{a}_{rk} \ge 0
            $$
            
            - **Ajuste de Signos:** Al resolver el sistema se obtiene un rango permisible para la variable transformada $[L_1 \le c_j' \le L_2]$. Para recuperar el intervalo permisible del costo unitario original ($c_j$), **se multiplican los límites por $-1$ e invierten su orden**:
            $[-L_2 \le c_j^{\text{nuevo}} \le -L_1]$