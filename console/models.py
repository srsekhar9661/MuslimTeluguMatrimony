from django.db import models


class Banner(models.Model):
    text = models.CharField(max_length=200)
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.text


class FAQ(models.Model):
    question = models.CharField(max_length=200)
    answer = models.TextField()

    def __str__(self):
        return self.question


class SuccessStory(models.Model):
    title = models.CharField(max_length=100)
    body = models.TextField(help_text="Publish only real stories, with the couple's consent.")

    def __str__(self):
        return self.title
