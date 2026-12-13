"""Atlas tiles. Values are sRGB, metallic, perceptual roughness, surface family."""
FINISH = {
    'steel':('#939a99',.84,.34,'metal'), 'bright':('#c5c8bc',.87,.26,'metal'),
    'iron':('#434949',.73,.49,'metal'), 'gunmetal':('#384247',.74,.39,'metal'),
    'brass':('#b38a44',.82,.35,'metal'), 'gold':('#d0a04e',.83,.30,'metal'),
    'copper':('#8f6651',.76,.45,'metal'), 'rust':('#804735',.42,.7,'oxide'),
    'wood':('#845531',.02,.47,'wood'), 'black':('#282827',.02,.53,'plastic'),
    'red':('#a43832',.12,.48,'paint'), 'wine':('#6c182a',.04,.23,'glass'),
    'amber':('#523424',.09,.19,'glass'), 'cap':('#b39c68',.59,.36,'metal'),
    'cream':('#dcd0a1',.01,.59,'paper'), 'paper':('#d5cbbb',.01,.79,'paper'),
    'kraft':('#af9978',.01,.84,'paper'), 'green':('#557548',.12,.52,'paint'),
    'teal':('#477c76',.50,.51,'oxide'), 'blue':('#334f92',.08,.40,'paint'),
    'purple':('#8d658c',.03,.69,'paper'), 'pink':('#dc3b88',.01,.58,'rubber'),
    'rubber':('#343231',0,.77,'rubber'), 'lens':('#b7c6bc',.56,.19,'glass'),
    'water':('#acbbb8',.11,.28,'plastic'), 'stone':('#645b4f',.04,.86,'stone'),
    'turquoise':('#248674',.04,.43,'paint'), 'ochre':('#c29d3a',.10,.43,'paint'),
    'ivory':('#d9c99a',.04,.37,'plastic'), 'cherry':('#832538',.06,.44,'paint'),
    'jade':('#55705b',.16,.77,'stone'), 'navy':('#35344a',.28,.39,'paint')
}
TILES = list(FINISH)
