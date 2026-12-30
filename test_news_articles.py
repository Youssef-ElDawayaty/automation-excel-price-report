from io import BytesIO
import unittest
from unittest.mock import patch

from PIL import Image

from news_articles import fetch_article


class FetchArticleTests(unittest.TestCase):
    def test_fetches_open_graph_title_and_image(self) -> None:
        image_buffer = BytesIO()
        Image.new("RGB", (120, 70), "#D71920").save(image_buffer, format="PNG")
        image_data = image_buffer.getvalue()
        article_html = """
            <meta property="og:title" content="عنوان الخبر | آراب فاينانس">
            <meta property="og:image" content="https://gallary.arabfinance.com/Large/image.png">
        """.encode("utf-8")

        def read_resource(url: str) -> tuple[bytes, str | None, str]:
            if url.endswith("example"):
                return article_html, "utf-8", url
            return image_data, None, url

        with patch("news_articles._read_url", side_effect=read_resource):
            article = fetch_article(
                "https://www.arabfinance.com/ar/news/newdetails/example"
            )

        self.assertEqual(article.title, "عنوان الخبر")
        self.assertEqual(article.image, image_data)

    def test_rejects_urls_outside_arabfinance(self) -> None:
        with self.assertRaisesRegex(ValueError, "Arab Finance URL"):
            fetch_article("https://example.com/article")


if __name__ == "__main__":
    unittest.main()
