
insert into linguaflow.languages (name, code)
values
    ('Английский', 'en'),
    ('Немецкий', 'de'),
    ('Французский', 'fr'),
    ('Испанский', 'es'),
    ('Итальянский', 'it'),
    ('Китайский', 'zh'),
    ('Японский', 'ja'),
    ('Корейский', 'ko')
on conflict (code) do nothing;