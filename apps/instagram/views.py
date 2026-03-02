"""
Instagram Views
API endpoints for Instagram operations
"""
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from .models import ScheduledPost
from .services import InstagramService


@api_view(['GET'])
def list_scheduled_posts(request):
    """List scheduled posts for a user"""
    telegram_user_id = request.query_params.get('telegram_user_id')
    
    if not telegram_user_id:
        return Response(
            {'error': 'telegram_user_id required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    instagram_service = InstagramService()
    posts = instagram_service.get_scheduled_posts(int(telegram_user_id))
    
    posts_data = [
        {
            'id': post.id,
            'post_type': post.post_type,
            'caption': post.caption,
            'scheduled_time': post.scheduled_time,
            'status': post.status,
        }
        for post in posts
    ]
    
    return Response(posts_data)


@api_view(['POST'])
def schedule_post(request):
    """Schedule a new Instagram post"""
    # This endpoint would be called by the bot service
    # when user confirms a post to be scheduled
    
    data = request.data
    required_fields = ['telegram_user_id', 'caption', 'media_paths', 'scheduled_time']
    
    for field in required_fields:
        if field not in data:
            return Response(
                {'error': f'{field} is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    instagram_service = InstagramService()
    
    try:
        scheduled_post = instagram_service.create_scheduled_post(
            telegram_user_id=data['telegram_user_id'],
            caption=data['caption'],
            media_paths=data['media_paths'],
            scheduled_time=data['scheduled_time'],
            post_type=data.get('post_type', 'photo'),
            hashtags=data.get('hashtags', [])
        )
        
        return Response({
            'success': True,
            'post_id': scheduled_post.id,
            'scheduled_time': scheduled_post.scheduled_time
        })
        
    except Exception as e:
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
def cancel_post(request, post_id):
    """Cancel a scheduled post"""
    instagram_service = InstagramService()
    
    success = instagram_service.cancel_scheduled_post(post_id)
    
    if success:
        return Response({'success': True})
    else:
        return Response(
            {'error': 'Post not found or cannot be cancelled'},
            status=status.HTTP_400_BAD_REQUEST
        )
