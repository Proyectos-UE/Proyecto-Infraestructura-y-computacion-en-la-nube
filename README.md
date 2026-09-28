# **Football Injuries API**

REST API built with **FastAPI** for querying and managing football injury data.

The project uses a CSV dataset containing information about player injuries, clubs, leagues, seasons and missed games.

## **Features**

* Get football injuries
* Filter injuries by:

  * Player
  * Club
  * Injury
  * Season
  * League
  * Player position
* Pagination
* Get an injury by ID
* Create, update and delete injuries
* General injury statistics
* Statistics by player
* Statistics by club
* Statistics by season
* Get the top 10 most common injuries
* API key authentication for admin operations
* Data persistence in CSV

## **Technologies**

* Python
* FastAPI
* Pydantic
* Pandas
* Uvicorn
* python-dotenv

## **Project Structure**

```text
football-injuries-api/

│
├── app.py
├── data/
│   └── dataset_injuries.csv
├── .env
├── .gitignore
└── README.md
```

## **Installation**

Clone the repository and install the dependencies:

```bash
pip install fastapi uvicorn pandas pydantic python-dotenv
```

## **Environment Variables**

Create a `.env` file in the project root:

```env
ADMIN_API_KEY=your-secret-key
```

The `.env` file should not be committed to the repository.

## **Run the API**

Start the development server with:

```bash
uvicorn app:app --reload
```

The API will be available at:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

## **Endpoints**

### **Public endpoints**

| Method | Endpoint                      | Description                              |
| ------ | ----------------------------- | ---------------------------------------- |
| GET    | `/health`                     | Check API status                         |
| GET    | `/injuries`                   | Get injuries with filters and pagination |
| GET    | `/injuries/{id}`              | Get an injury by ID                      |
| GET    | `/stats`                      | General injury statistics                |
| GET    | `/stats/player/{player_name}` | Player injury statistics                 |
| GET    | `/stats/club/{club}`          | Club injury statistics                   |
| GET    | `/stats/season/{season}`      | Season injury statistics                 |
| GET    | `/stats/injuries/top`         | Get the top 10 most common injuries      |

### **Admin endpoints**

The following endpoints require the `api-key` header:

| Method | Endpoint         | Description      |
| ------ | ---------------- | ---------------- |
| POST   | `/injuries`      | Create an injury |
| PUT    | `/injuries/{id}` | Update an injury |
| DELETE | `/injuries/{id}` | Delete an injury |

Example header:

```text
api-key: your-secret-key
```

## **Filtering**

The `/injuries` endpoint supports multiple filters:

* `player`
* `club`
* `injury`
* `season`
* `league`
* `position`

Examples:

```text
/injuries?player=Messi
```

```text
/injuries?club=Barcelona&season=23/24
```

```text
/injuries?league=La Liga&position=Defender
```

Pagination can also be combined with filters:

```text
/injuries?season=23/24&page=2&limit=10
```

The `page` parameter starts at `1`, and `limit` accepts values from `1` to `100`, with a default value of `20`.

## **Authentication**

Read operations are publicly accessible.

Operations that modify the dataset require an administrator API key:

* `POST`
* `PUT`
* `DELETE`

The API key is stored in an environment variable and is not included in the source code.
