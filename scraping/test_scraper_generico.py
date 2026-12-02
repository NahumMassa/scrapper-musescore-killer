import unittest

from scraper_generico import enlaces_audio


class EnlacesAudio(unittest.TestCase):
    def test_solo_archivos_directos(self):
        html = """
        <audio src="a.mp3?x=1"></audio>
        <audio><source src="/b.OGG"></audio>
        <a href="https://otro.com/c.wav">c</a>
        <a href="lista.m3u8">hls</a>
        <a href="pagina.html">no</a>
        <a href="a.mp3?x=1">repetido</a>
        """
        self.assertEqual(
            enlaces_audio(html, "https://ej.com/dir/"),
            ["https://ej.com/b.OGG", "https://ej.com/dir/a.mp3?x=1", "https://otro.com/c.wav"],
        )


if __name__ == "__main__":
    unittest.main()
